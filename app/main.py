"""FastAPI app: Planner API (web UI, planning agents) and Agent API (pipeline agents). See docs/03-api-contract.md."""
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, matcher, services
from .checks import PageFetcher, robots_allows
from .geo import geocode
from .services import ApiError

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"


# ---------------------------------------------------------------- request bodies

class TripIn(BaseModel):
    name: str = Field(min_length=1)
    organizer: str | None = None
    description: str | None = None
    age_group: str | None = None
    location_name: str = Field(min_length=2)
    lat: float | None = None
    lng: float | None = None
    radius_km: float = Field(50, gt=0, le=300)
    date_from: date
    date_to: date


class TripPatch(BaseModel):
    name: str | None = None
    organizer: str | None = None
    description: str | None = None
    age_group: str | None = None
    location_name: str | None = None
    lat: float | None = None
    lng: float | None = None
    radius_km: float | None = Field(None, gt=0, le=300)
    date_from: date | None = None
    date_to: date | None = None


class VerifyIn(BaseModel):
    verified_by: str = Field(min_length=1, max_length=80)


class SourceIn(BaseModel):
    area_id: str | None = None
    scope: str = "area"
    name: str
    url: str
    kind: str
    evidence: dict = {}
    excluded: bool = False
    excluded_reason: str | None = None


class AreaPatch(BaseModel):
    status: str


class PageCheckIn(BaseModel):
    page_url: str | None = None


class RankIn(BaseModel):
    rank: int = Field(ge=1)
    reason: str
    suitability: str = "ok"


class EventPatch(BaseModel):
    status: str | None = None
    merge_into: str | None = None
    category: str | None = None
    conflict_note: str | None = None
    note: str | None = None


def _dump(model: BaseModel, exclude_unset=False) -> dict:
    data = model.model_dump(exclude_unset=exclude_unset)
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in data.items()}


def create_app(db_path: str | None = None, fetcher=None, geocoder=None, robots=None, demo: bool | None = None,
               web_dir: Path | None = ROOT / "web") -> FastAPI:
    app = FastAPI(title="Magic Event Feeder", version="0.1.0")
    db_path = db_path or os.environ.get("EVENT_FEED_DB", str(ROOT / "data" / "events.db"))
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(db_path)
    fetcher = fetcher or PageFetcher()
    geocoder = geocoder or geocode
    robots = robots or robots_allows
    demo = os.environ.get("ENABLE_DEMO_ENDPOINTS") == "1" if demo is None else demo
    app.state.conn = conn

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        parts = [f"{'.'.join(str(x) for x in e['loc'][1:]) or 'body'}: {e['msg']}" for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": {"error": "; ".join(parts),
                                                                 "fix": "Correct these fields; see docs/03-api-contract.md."}})

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status, content={"detail": {"error": exc.error, "fix": exc.fix}})

    def now() -> str:
        return db.now_iso()

    def meta(x_agent, x_skill_version, x_model) -> dict:
        return {"agent": x_agent, "skill_version": x_skill_version, "model": x_model}

    # ============================================================ Planner API

    @app.get("/config")
    def config():
        return {"demo": demo}

    @app.get("/trips")
    def list_trips():
        ids = [r["id"] for r in conn.execute("SELECT id FROM trip ORDER BY date_from")]
        return {"trips": [services.trip_summary(conn, i) for i in ids]}

    @app.post("/trips", status_code=201)
    def create_trip(body: TripIn):
        with db.lock():
            return services.create_trip(conn, _dump(body), geocoder, now())

    @app.patch("/trips/{trip_id}")
    def update_trip(trip_id: str, body: TripPatch):
        with db.lock():
            return services.update_trip(conn, trip_id, _dump(body, exclude_unset=True), geocoder, now())

    @app.get("/trips/{trip_id}/events")
    def trip_events(trip_id: str, status: str | None = None, min_confidence: int | None = Query(None, ge=0, le=100),
                    category: str | None = None, detail: str = "full"):
        statuses = [s.strip() for s in status.split(",")] if status else None
        return services.trip_events(conn, trip_id, statuses, min_confidence, category, detail)

    @app.get("/events/{event_id}")
    def event_detail(event_id: str, trip: str | None = None):
        return services.event_detail(conn, event_id, trip)

    @app.post("/trips/{trip_id}/viewed")
    def mark_viewed(trip_id: str):
        services.trip_summary(conn, trip_id)  # 404 if missing
        ts = now()
        with db.lock():
            matcher.mark_viewed(conn, trip_id, ts)
        return {"trip_id": trip_id, "last_viewed_at": ts}

    @app.post("/sources/{source_id}/verify")
    def verify(source_id: str, body: VerifyIn):
        with db.lock():
            return services.verify_source(conn, source_id, body.verified_by.strip(), now())

    @app.delete("/sources/{source_id}/verify")
    def unverify(source_id: str):
        with db.lock():
            return services.verify_source(conn, source_id, None, now())

    # ------------------------------------------------------------ demo only

    def _require_demo():
        if not demo:
            raise ApiError(404, "Demo endpoints are switched off", "Start the server with ENABLE_DEMO_ENDPOINTS=1.")

    def _runs() -> list[dict]:
        out = []
        for f in RUNS_DIR.glob("*.json"):
            try:
                out.append(json.loads(f.read_text()))
            except ValueError:
                continue
        return out

    @app.post("/trips/{trip_id}/refresh", status_code=202)
    def refresh(trip_id: str, request: Request):
        _require_demo()
        trip = services.trip_summary(conn, trip_id)
        area_id = trip["area"]["id"]
        for run in _runs():
            if run.get("area_id") == area_id and run.get("status") == "running":
                return {"run_id": run["run_id"]}
        run_id = "r_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        RUNS_DIR.mkdir(exist_ok=True)
        (RUNS_DIR / f"{run_id}.json").write_text(json.dumps(
            {"run_id": run_id, "trip_id": trip_id, "area_id": area_id, "status": "running", "steps": [], "counts": {},
             "log": ["queued"], "cost_usd": 0, "started_at": now(), "finished_at": None}))
        api = os.environ.get("EVENT_FEED_API") or str(request.base_url).rstrip("/")
        subprocess.Popen([sys.executable, "-m", "pipeline.run", "--area", area_id, "--trip", trip_id, "--run-id", run_id],
                         cwd=ROOT, env={**os.environ, "EVENT_FEED_API": api},
                         stdout=subprocess.DEVNULL, stderr=open(RUNS_DIR / f"{run_id}.stderr.log", "w"))
        return {"run_id": run_id}

    @app.get("/pipeline-runs/{run_id}")
    def pipeline_run(run_id: str):
        _require_demo()
        f = RUNS_DIR / f"{Path(run_id).name}.json"
        if not f.exists():
            raise ApiError(404, f"run {run_id} not found", "Start one with POST /trips/{id}/refresh.")
        return json.loads(f.read_text())

    # ============================================================ Agent API

    @app.get("/areas")
    def areas(status: str | None = None):
        rows = conn.execute("SELECT * FROM area" + (" WHERE status = ?" if status else ""), (status,) if status else ())
        return {"areas": [dict(r) for r in rows]}

    @app.get("/areas/{area_id}")
    def area(area_id: str):
        row = conn.execute("SELECT * FROM area WHERE id = ?", (area_id,)).fetchone()
        if row is None:
            raise ApiError(404, f"area {area_id} not found", "GET /areas lists them.")
        return {"area": dict(row)}

    @app.patch("/areas/{area_id}")
    def patch_area(area_id: str, body: AreaPatch):
        if body.status not in ("pending", "active", "dormant"):
            raise ApiError(422, f"Unknown status '{body.status}'", "Use pending, active or dormant.")
        area(area_id)
        conn.execute("UPDATE area SET status = ?, last_scouted_at = CASE WHEN ? = 'active' THEN ? ELSE last_scouted_at END "
                     "WHERE id = ?", (body.status, body.status, now(), area_id))
        return area(area_id)

    @app.get("/areas/{area_id}/windows")
    def area_windows(area_id: str):
        return services.windows(conn, area_id)

    @app.post("/areas/{area_id}/match")
    def match(area_id: str):
        area(area_id)
        with db.lock():
            return {"results": matcher.match_area(conn, area_id, now())}

    @app.get("/sources")
    def sources(area: str | None = None, scope: str | None = None):
        return {"sources": services.list_sources(conn, area, scope)}

    @app.get("/sources/{source_id}")
    def source(source_id: str):
        row = conn.execute("SELECT * FROM source WHERE id = ?", (source_id,)).fetchone()
        if row is None:
            raise ApiError(404, f"source {source_id} not found", "GET /sources?area=<id> lists them.")
        return {"source": services._source_json(row, breakdown=True)}

    @app.post("/sources")
    def create_source(body: SourceIn):
        with db.lock():
            return services.create_source(conn, _dump(body), robots, now())

    @app.post("/sources/{source_id}/page-check")
    def page_check(source_id: str, body: PageCheckIn):
        with db.lock():
            return services.page_check(conn, source_id, body.page_url, fetcher)

    @app.post("/events")
    async def post_event(request: Request, x_agent: str | None = Header(None), x_skill_version: str | None = Header(None),
                         x_model: str | None = Header(None)):
        try:
            body = await request.json()
        except ValueError:
            raise ApiError(422, "Body is not JSON", "Send one event as a JSON object.")
        if not isinstance(body, dict):
            raise ApiError(422, "Body must be one event object", "Post events one at a time.")
        missing = [k for k in ("source_id", "area_id", "page_url", "name", "category", "kind", "start", "end", "evidence_quote")
                   if not body.get(k)]
        if missing:
            raise ApiError(422, f"Missing fields: {', '.join(missing)}", "See the event-extraction skill for the full shape.")
        with db.lock():
            return services.ingest_event(conn, body, meta(x_agent, x_skill_version, x_model), fetcher, geocoder, now(), date.today())

    @app.post("/events/{event_id}/recheck")
    def recheck(event_id: str):
        return services.recheck_event(conn, event_id, fetcher)

    @app.get("/events")
    def events(status: str = "unverified", area: str | None = None):
        return {"events": services.review_queue(conn, area, status)}

    @app.patch("/events/{event_id}")
    def patch_event(event_id: str, body: EventPatch, x_agent: str | None = Header(None), x_skill_version: str | None = Header(None),
                    x_model: str | None = Header(None)):
        with db.lock():
            return services.review_event(conn, event_id, _dump(body, exclude_unset=True), meta(x_agent, x_skill_version, x_model), now())

    @app.get("/trip-events")
    def trip_events_needing_rank(trip: str, needs_rank: str | None = None):  # flag accepted in any form
        return services.needs_rank(conn, trip)

    @app.put("/trip-events/{trip_id}/{event_id}/rank")
    def put_rank(trip_id: str, event_id: str, body: RankIn):
        with db.lock():
            return services.set_rank(conn, trip_id, event_id, body.model_dump())

    if web_dir is not None and Path(web_dir).is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return app


app = create_app()
