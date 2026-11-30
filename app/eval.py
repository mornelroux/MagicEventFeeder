"""Golden-set evaluation: compares stored events with expected results (human_checked says which a person has verified).

    uv run python -m app.eval                       # data/events.db vs tests/golden/hermanus.json
    uv run python -m app.eval --write docs/eval     # also save a dated markdown report

Plain code, read-only. Answers "did we get it right?" (recall, false inclusions, field accuracy) and
"what did a change do?" (results grouped by the skill version and model that wrote each event).
"""
import argparse
import json
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path

from rapidfuzz import fuzz, utils

from .checks import normalize

ROOT = Path(__file__).resolve().parent.parent
NAME_MATCH = 88  # token-set similarity on normalised names


def _score(a: str, b: str) -> float:
    return fuzz.token_set_ratio(normalize(a), normalize(b), processor=utils.default_process)


def _names(g: dict) -> list[str]:
    return [g["name"], *g.get("aliases", [])]


def _overlaps(e, window) -> bool:
    return e["start"] <= window["to"] and e["end"] >= window["from"]


def evaluate(conn: sqlite3.Connection, golden: dict, area_id: str) -> dict:
    conn.row_factory = sqlite3.Row
    windows = golden["windows"]
    all_events = conn.execute("SELECT * FROM event WHERE area_id = ? AND merged_into IS NULL", (area_id,)).fetchall()
    active = [e for e in all_events if e["status"] == "active"]
    versions = {r["event_id"]: f"{r['skill_version'] or '?'} / {r['model'] or '?'}" for r in conn.execute(
        "SELECT event_id, skill_version, model FROM event_source WHERE agent IS NULL OR agent NOT IN ('reviewer', 'scheduler')")}

    present = [g for g in golden["events"] if g["expect"] == "present"]
    # Greedy one-to-one matching: best name score first, so similar names (two Christmas Lights) can't share a match.
    pairs = []
    for g in present:
        for e in active:
            if not any(_overlaps(e, windows[w]) for w in g["windows"]):
                continue
            if g.get("town") and g["town"].lower() not in f"{e['town'] or ''} {e['venue'] or ''}".lower():
                continue
            s = max(_score(n, e["name"]) for n in _names(g))
            if s >= NAME_MATCH:
                pairs.append((s, g["id"], e["id"]))
    matched, used = {}, set()
    for s, gid, eid in sorted(pairs, reverse=True):
        if gid not in matched and eid not in used:
            matched[gid] = eid
            used.add(eid)
    by_id = {e["id"]: e for e in active}

    rows, field_errors = [], 0
    for g in present:
        e = by_id.get(matched.get(g["id"]))
        problems = []
        if e:
            if e["kind"] != g["kind"]:
                problems.append(f"kind {e['kind']} (expected {g['kind']})")
            if e["category"] != g["category"]:
                problems.append(f"category {e['category']} (expected {g['category']})")
            if g["kind"] not in ("recurring", "season") and "start" in g and (e["start"], e["end"]) != (g["start"], g["end"]):
                problems.append(f"dates {e['start']}..{e['end']} (expected {g['start']}..{g['end']})")
            if g.get("date_precision") and e["date_precision"] != g["date_precision"]:
                problems.append(f"precision {e['date_precision']} (expected {g['date_precision']})")
            field_errors += bool(problems)
        rows.append({"id": g["id"], "name": g["name"], "found": e is not None, "stored_as": e["name"] if e else None,
                     "event_id": e["id"] if e else None, "problems": problems, "version": versions.get(e["id"]) if e else None,
                     "human_checked": g.get("human_checked", False)})

    negatives = []
    for g in (g for g in golden["events"] if g["expect"] == "absent"):
        hits = [e["name"] for e in all_events if max(_score(n, e["name"]) for n in _names(g)) >= NAME_MATCH]
        negatives.append({"id": g["id"], "name": g["name"], "stored": hits, "reason": g["reason"]})

    in_scope = [e for e in active if any(_overlaps(e, w) for w in windows.values())]
    unexpected = [{"event_id": e["id"], "name": e["name"], "start": e["start"], "end": e["end"], "version": versions.get(e["id"])}
                  for e in in_scope if e["id"] not in used]

    found = sum(r["found"] for r in rows)
    by_version = defaultdict(lambda: {"found": 0, "field_errors": 0, "unexpected": 0})
    for r in rows:
        if r["found"]:
            by_version[r["version"]]["found"] += 1
            by_version[r["version"]]["field_errors"] += bool(r["problems"])
    for u in unexpected:
        by_version[u["version"]]["unexpected"] += 1

    return {
        "recall": {"found": found, "expected": len(present)},
        "field_accuracy": {"correct": found - field_errors, "found": found},
        "false_inclusions": sum(bool(n["stored"]) for n in negatives),
        "unexpected": unexpected,
        "precision_vs_golden": {"matched": len(used), "active_in_windows": len(in_scope)},
        "rows": rows, "negatives": negatives, "by_version": dict(by_version),
        "human_checked": sum(g.get("human_checked", False) for g in golden["events"]), "golden_size": len(golden["events"]),
    }


def report(res: dict, golden_path: str, area_id: str) -> str:
    r, f, p = res["recall"], res["field_accuracy"], res["precision_vs_golden"]
    out = [f"# Golden-set evaluation · {date.today().isoformat()}", "",
           f"Area `{area_id}` vs `{golden_path}` · golden entries checked by a human: {res['human_checked']}/{res['golden_size']}", "",
           "| Metric | Result |", "|---|---|",
           f"| Recall (expected events found) | **{r['found']}/{r['expected']}** |",
           f"| Field accuracy of found events (kind, category, dates) | **{f['correct']}/{f['found']}** |",
           f"| False inclusions (must-not-store events stored) | **{res['false_inclusions']}** |",
           f"| Active events in trip windows matched to golden | {p['matched']}/{p['active_in_windows']} (others listed below for review) |",
           "", "## Expected events", "", "| | Golden | Stored as | Problems | Skill version / model |", "|---|---|---|---|---|"]
    for row in res["rows"]:
        mark = "✓" if row["found"] and not row["problems"] else ("⚠" if row["found"] else "✗ missing")
        out.append(f"| {mark} | {row['id']} {row['name']} | {row['stored_as'] or '—'} | {'; '.join(row['problems']) or '—'} | {row['version'] or '—'} |")
    out += ["", "## Must not be stored", "", "| | Golden | Why | Found in store |", "|---|---|---|---|"]
    for n in res["negatives"]:
        out.append(f"| {'✗' if n['stored'] else '✓'} | {n['id']} {n['name']} | {n['reason']} | {', '.join(n['stored']) or '—'} |")
    out += ["", "## Unexpected active events (not in the golden set: check by hand, then add to golden or fix)", ""]
    out += [f"- {u['name']} ({u['start']}..{u['end']}) · {u['version'] or '?'}" for u in res["unexpected"]] or ["- none"]
    out += ["", "## By skill version / model", "", "| Version | Found | With field errors | Unexpected |", "|---|---|---|---|"]
    out += [f"| {v} | {d['found']} | {d['field_errors']} | {d['unexpected']} |" for v, d in res["by_version"].items()]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "events.db"))
    ap.add_argument("--golden", default=str(ROOT / "tests" / "golden" / "hermanus.json"))
    ap.add_argument("--area", default="a_hermanus-western-cape")
    ap.add_argument("--write", help="directory to save a dated markdown report")
    args = ap.parse_args(argv)
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    golden = json.loads(Path(args.golden).read_text())
    res = evaluate(conn, golden, args.area)
    text = report(res, Path(args.golden).relative_to(ROOT).as_posix() if args.golden.startswith(str(ROOT)) else args.golden, args.area)
    print(text)
    if args.write:
        out = Path(args.write)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"eval-{date.today().isoformat()}.md").write_text(text)


if __name__ == "__main__":
    main()
