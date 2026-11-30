"""The scheduler's plumbing, with no model calls: steps, run file, matcher call, skipping rules."""
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from pipeline import run as pipeline_run
from tests.test_api_flow import FakeFetcher, fake_geocoder, fake_robots, FYNARTS
from app.main import create_app


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_run, "RUNS_DIR", tmp_path)
    app = create_app(":memory:", fetcher=FakeFetcher(), geocoder=fake_geocoder, robots=fake_robots, demo=False, web_dir=None)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(config)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.05)
    monkeypatch.setenv("EVENT_FEED_API", base)
    yield httpx.Client(base_url=base)
    srv.should_exit = True
    t.join(timeout=5)


def test_dry_run_new_area_then_existing_area(server, tmp_path):
    trip = server.post("/trips", json={"name": "Weber", "location_name": "Hermanus, Western Cape", "radius_km": 50,
                                       "date_from": "2027-06-20", "date_to": "2027-07-05"}).json()["trip"]
    area_id = trip["area"]["id"]

    # new area, no sources: scout runs (dry), finder has nothing to read, area stays pending
    assert pipeline_run.main(["--area", area_id, "--trip", trip["id"], "--run-id", "r1", "--dry-run"]) == 0
    r1 = json.loads((tmp_path / "r1.json").read_text())
    steps = {s["name"]: s["status"] for s in r1["steps"]}
    assert r1["status"] == "done" and steps["scout"] == "done" and steps["matcher"] == "done"
    assert steps["reviewer"] == "skipped" and steps["tailor"] == "skipped"

    # once a source exists: scout is skipped, one finder job, area activated
    server.post("/sources", json={"area_id": area_id, "name": "FynArts", "url": FYNARTS, "kind": "organiser"})
    assert pipeline_run.main(["--area", area_id, "--run-id", "r2", "--dry-run"]) == 0
    r2 = json.loads((tmp_path / "r2.json").read_text())
    steps = {s["name"]: s for s in r2["steps"]}
    assert steps["scout"]["status"] == "skipped" and steps["finder"]["total"] == 1 and steps["finder"]["done"] == 1
    assert server.get(f"/areas/{area_id}").json()["area"]["status"] == "active"
    assert any(line.startswith("matcher:") for line in r2["log"]) and r2["cost_usd"] == 0


def test_dry_run_tailors_every_trip_needing_ranks(server, tmp_path):
    from app.main import create_app  # noqa: F401  (server fixture already running)
    area = None
    for dates in (("2027-06-20", "2027-07-05"), ("2026-12-01", "2026-12-10")):
        t = server.post("/trips", json={"name": f"T {dates[0]}", "location_name": "Hermanus, Western Cape", "radius_km": 50,
                                        "date_from": dates[0], "date_to": dates[1]}).json()["trip"]
        area = t["area"]["id"]
    src = server.post("/sources", json={"area_id": area, "name": "FynArts", "url": FYNARTS, "kind": "organiser"}).json()["source"]
    eid = server.post("/events", json={"source_id": src["id"], "area_id": area, "page_url": FYNARTS, "name": "Hermanus FynArts Festival",
                                       "category": "arts", "kind": "run", "start": "2027-06-24", "end": "2027-07-04", "town": "Hermanus",
                                       "evidence_quote": "FynArts Festival: 24 June 2027 – 4 July 2027"}).json()["event_id"]
    server.patch(f"/events/{eid}", json={"status": "active"})
    assert pipeline_run.main(["--area", area, "--run-id", "r3", "--dry-run"]) == 0
    r3 = json.loads((tmp_path / "r3.json").read_text())
    tailor = next(s for s in r3["steps"] if s["name"] == "tailor")
    assert tailor["status"] == "done" and tailor["total"] == 1 and tailor["done"] == 1  # only the trip with a matched event
