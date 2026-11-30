"""Scheduler: runs one area's pipeline with headless Claude Code agents that work only through the Agent API.

    python -m pipeline.run --area a_hermanus-western-cape [--trip t_123] [--run-id r_x] [--dry-run]

Order: Scout (only if the area has no sources) -> Finder per source (parallel) -> Reviewer -> Matcher -> Tailor per trip (parallel).
Progress is written to runs/<run_id>.json, which GET /pipeline-runs/{id} serves to the demo screen.
Weekly use: run this for every area with an upcoming trip (e.g. from cron).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = ROOT / "pipeline"  # agents run here so pipeline/.claude/skills load
SKILLS = PIPELINE_DIR / ".claude" / "skills"
RUNS_DIR = ROOT / "runs"

# Model per agent: cheap where volume is high, stronger where judgement matters (docs/02 §4).
AGENTS = {
    "scout": {"model": "sonnet", "skills": ["source-trust", "event-feed-api"], "budget": 0.60,
              "tools": ["Skill", "WebSearch", "WebFetch", "Bash(curl:*)"]},
    "finder": {"model": "haiku", "skills": ["event-extraction", "event-feed-api"], "budget": 0.15,
               "tools": ["Skill", "WebFetch", "Bash(curl:*)"]},
    "reviewer": {"model": "sonnet", "skills": ["event-review", "event-feed-api"], "budget": 0.40,
                 "tools": ["Skill", "WebFetch", "Bash(curl:*)"]},
    "tailor": {"model": "haiku", "skills": ["trip-ranking", "event-feed-api"], "budget": 0.10,
               "tools": ["Skill", "Bash(curl:*)"]},
}
MAX_RUN_COST_USD = float(os.environ.get("MAX_RUN_COST_USD", "2.00"))
FINDER_CONCURRENCY = int(os.environ.get("FINDER_CONCURRENCY", "4"))
TAILOR_CONCURRENCY = int(os.environ.get("TAILOR_CONCURRENCY", "3"))


def skill_version(agent: str) -> str:
    h = hashlib.sha256()
    for name in AGENTS[agent]["skills"]:
        h.update((SKILLS / name / "SKILL.md").read_bytes())
    return h.hexdigest()[:10]


class Run:
    """Run state, saved to runs/<id>.json after every change."""

    def __init__(self, run_id: str, area_id: str, trip_id: str | None):
        self.lock = threading.Lock()
        self.path = RUNS_DIR / f"{run_id}.json"
        self.data = {"run_id": run_id, "trip_id": trip_id, "area_id": area_id, "status": "running",
                     "steps": [{"name": n, "status": "pending", "done": 0, "total": 0, "note": ""}
                               for n in ("scout", "finder", "reviewer", "matcher", "tailor")],
                     "counts": {"events_created": 0, "events_updated": 0, "rejected": 0},
                     "log": [], "cost_usd": 0.0, "started_at": now(), "finished_at": None}
        self.save()

    def step(self, name: str, **kw):
        with self.lock:
            s = next(s for s in self.data["steps"] if s["name"] == name)
            s.update(kw)
            self.save()

    def log(self, line: str, cost: float = 0.0):
        with self.lock:
            self.data["log"].append(line)
            self.data["cost_usd"] = round(self.data["cost_usd"] + cost, 4)
            self.save()

    def save(self):
        RUNS_DIR.mkdir(exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1))
        tmp.replace(self.path)

    @property
    def over_budget(self) -> bool:
        return self.data["cost_usd"] >= MAX_RUN_COST_USD


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_agent(agent: str, task: str, api: str, dry_run: bool) -> tuple[str, float, bool]:
    """Run one headless Claude Code job. Returns (final text, cost in USD, ok)."""
    cfg = AGENTS[agent]
    prompt = (
        f"You are the Event Feed {agent}. Load and follow these skills: {', '.join(cfg['skills'])}.\n"
        f"Agent API base URL: {api}\n"
        f"On EVERY request send headers: X-Agent: {agent} | X-Skill-Version: {skill_version(agent)} | X-Model: {cfg['model']}\n"
        f"Use only the Agent API for data. Do not write files.\n\nTask:\n{task}\n\n"
        "Finish with one short line summarising what you did (counts).")
    if dry_run:
        return f"dry run: {agent} skipped", 0.0, True
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--model", cfg["model"],
           "--max-budget-usd", f"{cfg['budget']:.2f}", "--allowedTools", *cfg["tools"]]
    try:
        out = subprocess.run(cmd, cwd=PIPELINE_DIR, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return "timed out after 15 minutes", 0.0, False
    try:
        res = json.loads(out.stdout)
    except ValueError:
        return (out.stderr or out.stdout or "no output").strip()[-300:], 0.0, False
    cost = float(res.get("total_cost_usd") or 0.0)
    text = (res.get("result") or "").strip().splitlines()
    return (text[-1] if text else res.get("subtype", "")), cost, not res.get("is_error", False)


def counts(client: httpx.Client, area_id: str) -> tuple[int, int, int]:
    """(events in area, accepted writes, rejected writes), measured through the API."""
    n = sum(len(client.get("/events", params={"status": s, "area": area_id}).json()["events"])
            for s in ("unverified", "active", "cancelled", "inactive"))
    stats = [s["score_breakdown"] for s in client.get("/sources", params={"area": area_id}).json()["sources"]]
    return n, sum(b.get("accepted", 0) for b in stats), sum(b.get("rejected", 0) for b in stats)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True)
    ap.add_argument("--trip")
    ap.add_argument("--run-id", default="r_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"))
    ap.add_argument("--dry-run", action="store_true", help="exercise the scheduler without calling any model")
    args = ap.parse_args(argv)
    api = os.environ.get("EVENT_FEED_API", "http://localhost:8000").rstrip("/")
    run = Run(args.run_id, args.area, args.trip)
    client = httpx.Client(base_url=api, timeout=60, headers={"X-Agent": "scheduler"})
    try:
        _pipeline(run, client, api, args)
        run.data["status"] = "done"
    except Exception as exc:  # noqa: BLE001 - record any failure for the demo screen
        run.log(f"failed: {exc}")
        run.data["status"] = "failed"
    run.data["finished_at"] = now()
    run.save()
    return 0 if run.data["status"] == "done" else 1


def _pipeline(run: Run, client: httpx.Client, api: str, args):
    area = client.get(f"/areas/{args.area}").json()["area"]
    windows = client.get(f"/areas/{args.area}/windows").json()["windows"]
    area_ctx = json.dumps({"id": area["id"], "name": area["name"], "lat": area["lat"], "lng": area["lng"],
                           "radius_km": area["radius_km"]})
    before = counts(client, args.area)

    # 1. Scout, only for a new area
    sources = [s for s in client.get("/sources", params={"area": args.area}).json()["sources"] if not s["excluded"]]
    if sources:
        run.step("scout", status="skipped", note=f"area already has {len(sources)} sources")
    else:
        run.step("scout", status="running", total=1)
        text, cost, ok = run_agent("scout", f"Scout sources for this area: {area_ctx}\nTrip date windows: {json.dumps(windows)}",
                                   api, args.dry_run)
        run.log(f"scout: {text}", cost)
        sources = [s for s in client.get("/sources", params={"area": args.area}).json()["sources"] if not s["excluded"]]
        run.step("scout", status="done" if ok else "failed", done=1, note=f"{len(sources)} usable sources")
        if not ok and not sources:
            raise RuntimeError(f"Source Scout failed: {text}")
    if sources and area["status"] != "active":
        client.patch(f"/areas/{args.area}", json={"status": "active"})

    # 2. Finders in parallel, one job per source
    run.step("finder", status="running", total=len(sources), note=f"searching {len(windows)} trip window(s)")
    done, failed = [0], [0]

    def find(src):
        if run.over_budget:
            run.log(f"finder {src['name']}: skipped, run cost ceiling ${MAX_RUN_COST_USD:.2f} reached")
            return
        task = (f"Area: {area_ctx}\nTrip date windows: {json.dumps(windows)}\n"
                f"Source to read: {json.dumps({k: src[k] for k in ('id', 'name', 'url', 'kind')})}")
        text, cost, ok = run_agent("finder", task, api, args.dry_run)
        run.log(f"finder {src['name']}: {text}" + ("" if ok else " (failed)"), cost)
        with run.lock:
            done[0] += 1
            failed[0] += not ok
        run.step("finder", done=done[0])

    with ThreadPoolExecutor(max_workers=FINDER_CONCURRENCY) as pool:
        list(pool.map(find, sources))
    if sources and failed[0] == len(sources):
        run.step("finder", status="failed", note="every Finder job failed; see the log")
        raise RuntimeError("every Finder job failed (check `claude auth status` and the log)")
    run.step("finder", status="done", note=f"{failed[0]} of {len(sources)} jobs failed" if failed[0] else "")

    # 3. Reviewer clears the queue
    queue = client.get("/events", params={"status": "unverified", "area": args.area}).json()["events"]
    if not queue:
        run.step("reviewer", status="skipped", note="nothing to review")
    else:
        run.step("reviewer", status="running", total=len(queue))
        text, cost, ok = run_agent("reviewer", f"Area: {area_ctx}\nReview the queue: GET /events?status=unverified&area={args.area}",
                                   api, args.dry_run)
        run.log(f"reviewer: {text}", cost)
        left = len(client.get("/events", params={"status": "unverified", "area": args.area}).json()["events"])
        run.step("reviewer", status="done" if ok and left == 0 else "failed", done=len(queue) - left,
                 note=f"{left} still unverified" if left else "")

    # 4. Matcher (plain code)
    run.step("matcher", status="running")
    results = client.post(f"/areas/{args.area}/match").json()["results"]
    new, changed, removed = (sum(r[k] for r in results) for k in ("new", "changed", "removed"))
    run.log(f"matcher: {len(results)} trip(s) · {new} new, {changed} changed, {removed} removed")
    run.step("matcher", status="done", note=f"{new} new, {changed} changed, {removed} removed")

    # 5. Tailor, only for trips with new or changed events
    trip_ids = [args.trip] if args.trip else [w["trip_id"] for w in windows]
    todo = [t for t in dict.fromkeys(trip_ids) if client.get("/trip-events", params={"trip": t}).json()["needs_rank"]]
    if not todo:
        run.step("tailor", status="skipped", note="no new or changed events to rank")
    else:
        run.step("tailor", status="running", total=len(todo))
        # Trips are ranked independently (ranks are relative within one trip only), so one Tailor job per trip, in parallel.
        tailored = [0]

        def tailor(trip_id):
            if run.over_budget:
                run.log(f"tailor {trip_id}: skipped, run cost ceiling ${MAX_RUN_COST_USD:.2f} reached")
                return
            text, cost, ok = run_agent("tailor", f"Rank the events for trip {trip_id}: GET /trip-events?trip={trip_id}", api, args.dry_run)
            run.log(f"tailor {trip_id}: {text}", cost)
            with run.lock:
                tailored[0] += 1
            run.step("tailor", done=tailored[0])

        with ThreadPoolExecutor(max_workers=TAILOR_CONCURRENCY) as pool:
            list(pool.map(tailor, todo))
        unranked = 0 if args.dry_run else sum(client.get("/trip-events", params={"trip": t}).json()["needs_rank"] for t in todo)
        run.step("tailor", status="failed" if unranked else "done", note=f"{unranked} events still unranked" if unranked else "")

    after = counts(client, args.area)
    run.data["counts"] = {"events_created": after[0] - before[0], "events_updated": max(0, after[1] - before[1] - (after[0] - before[0])),
                          "rejected": after[2] - before[2]}
    run.log(f"done · cost ${run.data['cost_usd']:.3f}")


if __name__ == "__main__":
    sys.exit(main())
