"""Tracer bullet through both APIs (CLAUDE.md first slice):
trip -> source -> POST /events (quote checked) -> review -> match -> GetTripEvents."""
import hashlib
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.checks import Page
from app.main import create_app

HERMANUS = (-34.4187, 19.2345)
PLACES = {"hermanus, western cape": HERMANUS, "hermanus": HERMANUS, "hoedspruit, limpopo": (-24.355, 30.968),
          "hermanus cricket club, hermanus": (-34.4150, 19.2400), "various venues, hermanus": HERMANUS,
          "stanford": (-34.4417, 19.4589)}

FYNARTS = "https://www.hermanusfynarts.co.za/"
MARKET = "https://hermanuscountrymarket.co.za/"
AGGREGATOR = "https://allevents.in/hermanus/all"
PAGES = {
    FYNARTS: "Hermanus FynArts. FynArts Festival:  24 June 2027 – 4 July 2027. Tickets on sale soon.",
    MARKET: "The Hermanus Country Market is open every Saturday from 9am to 2pm at the Hermanus Cricket Club.",
    AGGREGATOR: "Hermanus Country Market · Saturdays 08:00 – 12:00 · Hermanus Cricket Club",
}


class FakeFetcher:
    def __init__(self):
        self.pages = dict(PAGES)

    def fetch(self, url, fresh=False):
        if url not in self.pages:
            raise RuntimeError("404")
        text = self.pages[url]
        return Page(url, text, hashlib.sha256(text.encode()).hexdigest())


def fake_geocoder(venue, town):
    for precision, key in (("venue", f"{venue}, {town}"), ("town", town)):
        if key and key.lower() in PLACES:
            return (*PLACES[key.lower()], precision)
    return None


def fake_robots(url):
    return ("kalfiefees" not in url, url.split("/")[2] + "/robots.txt")


@pytest.fixture
def client():
    fetcher = FakeFetcher()
    app = create_app(":memory:", fetcher=fetcher, geocoder=fake_geocoder, robots=fake_robots, demo=False, web_dir=None)
    c = TestClient(app)
    c.fetcher = fetcher
    return c


AGENT = {"X-Agent": "finder", "X-Skill-Version": "test", "X-Model": "haiku"}


def make_trip(client, **kw):
    body = {"name": "Weber · wine and birding", "description": "Retired couple, wine and birding", "age_group": "60+",
            "location_name": "Hermanus, Western Cape", "radius_km": 50, "date_from": "2027-06-20", "date_to": "2027-07-05"}
    body.update(kw)
    r = client.post("/trips", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def add_source(client, area_id, name, url, kind, upcoming=3, corroboration=2):
    r = client.post("/sources", json={"area_id": area_id, "name": name, "url": url, "kind": kind,
                                      "evidence": {"freshness": {"upcoming_count": upcoming},
                                                   "corroboration": [{}] * corroboration}})
    assert r.status_code == 200, r.text
    return r.json()["source"]


def post_event(client, source_id, area_id, **kw):
    body = {"source_id": source_id, "area_id": area_id, "page_url": FYNARTS, "name": "Hermanus FynArts Festival",
            "category": "arts", "kind": "run", "start": "2027-06-24", "end": "2027-07-04", "venue": "Various venues",
            "town": "Hermanus", "price_type": "unknown", "evidence_quote": "FynArts Festival: 24 June 2027 – 4 July 2027"}
    body.update(kw)
    r = client.post("/events", json=body, headers=AGENT)
    assert r.status_code == 200, r.text
    return r.json()


def test_first_slice_end_to_end(client):
    # 1. A trip in a new place creates a pending area
    created = make_trip(client)
    trip, area_id = created["trip"], created["trip"]["area"]["id"]
    assert created["coverage"] == "pending" and trip["area"]["status"] == "pending"

    # 2. Scout adds a source; scheduler activates the area
    fyn = add_source(client, area_id, "Hermanus FynArts", FYNARTS, "organiser")
    assert fyn["trust"]["band"] == "Very likely"
    client.patch(f"/areas/{area_id}", json={"status": "active"})
    assert client.get("/trips").json()["trips"][0]["coverage"] == "ready"

    # 3. Finder posts an event; the quote is checked against the page
    res = post_event(client, fyn["id"], area_id)
    assert res["result"] == "created"
    event_id = res["event_id"]

    # 4. Unverified events are not shown to planners yet
    assert client.get(f"/trips/{trip['id']}/events").json()["events"] == []
    queue = client.get(f"/events?status=unverified&area={area_id}").json()["events"]
    assert [e["id"] for e in queue] == [event_id]

    # 5. Reviewer activates; matcher links it to the trip
    client.patch(f"/events/{event_id}", json={"status": "active"}, headers={"X-Agent": "reviewer"})
    client.post(f"/areas/{area_id}/match")
    events = client.get(f"/trips/{trip['id']}/events").json()["events"]
    assert len(events) == 1
    ev = events[0]
    assert ev["name"] == "Hermanus FynArts Festival" and ev["trip"]["status"] == "new"
    assert ev["distance_km"] == 0.0 and ev["price"]["type"] == "unknown"
    assert ev["sources"][0]["url"] == FYNARTS and "24 June 2027" in ev["sources"][0]["quote"]
    assert ev["confidence"]["band"] == "Very likely"
    assert ev["confidence"]["explanation"].startswith("Best source") and ev["trip"]["rank_total"] == 1
    assert client.get(f"/events/{event_id}?trip={trip['id']}").json()["trip_summary"]["name"] == trip["name"]


def test_rejections(client):
    created = make_trip(client)
    area_id = created["trip"]["area"]["id"]
    fyn = add_source(client, area_id, "Hermanus FynArts", FYNARTS, "organiser")

    assert post_event(client, fyn["id"], area_id, evidence_quote="FynArts Festival: 20 June 2027")["reason"] == "quote_not_on_page"
    assert post_event(client, fyn["id"], area_id, start="2027-08-01", end="2027-08-02")["reason"] == "outside_windows"
    assert post_event(client, fyn["id"], area_id, category="church")["reason"] == "out_of_scope"
    assert post_event(client, fyn["id"], area_id, start="2027-07-04", end="2027-06-24")["reason"] == "date_invalid"
    assert post_event(client, fyn["id"], area_id, page_url="https://gone.example/x")["reason"] == "page_unreachable"
    # rejections lower the source's extraction score
    src = client.get(f"/sources/{fyn['id']}").json()["source"]
    assert src["score_breakdown"]["extraction"] < 8

    # robots.txt opt-out excludes the source; its events are refused
    kal = add_source(client, area_id, "Kalfiefees", "https://kalfiefees-hermanus.co.za/", "organiser")
    assert kal["excluded"] is True and "robots.txt" in kal["excluded_reason"]
    assert post_event(client, kal["id"], area_id)["reason"] == "source_excluded"


def test_conflict_verification_and_revisit(client):
    created = make_trip(client)
    trip_id, area_id = created["trip"]["id"], created["trip"]["area"]["id"]
    org = add_source(client, area_id, "Hermanus Country Market", MARKET, "organiser", corroboration=2)
    agg = add_source(client, area_id, "allevents.in", AGGREGATOR, "aggregator", upcoming=1, corroboration=0)
    client.patch(f"/areas/{area_id}", json={"status": "active"})

    market = dict(name="Hermanus Country Market", category="food_wine", kind="recurring", start="2027-06-20", end="2027-07-05",
                  venue="Hermanus Cricket Club", town="Hermanus", recurrence="every Saturday, 09:00 – 14:00")
    first = post_event(client, org["id"], area_id, page_url=MARKET, start_time="09:00",
                       evidence_quote="every Saturday from 9am to 2pm", **market)
    eid = first["event_id"]
    # lower-precedence aggregator disagrees on time: conflict recorded, organiser's value kept
    second = post_event(client, agg["id"], area_id, page_url=AGGREGATOR, start_time="08:00",
                        evidence_quote="Saturdays 08:00 – 12:00", **{**market, "name": "Hermanus Country Market (Saturdays)"})
    assert second == {"result": "duplicate", "reason": None, "event_id": eid, "dropped_tags": []}

    client.patch(f"/events/{eid}", json={"status": "active"})
    client.post(f"/areas/{area_id}/match")
    detail = client.get(f"/events/{eid}?trip={trip_id}").json()
    ev = detail["event"]
    assert ev["start_time"] == "09:00" and "start_time: 09:00 vs 08:00" in ev["conflict_note"]
    assert len(ev["sources"]) == 2
    organiser_score = ev["sources"][0]["trust"]["score"]
    assert ev["confidence"]["score"] == organiser_score - 20  # conflict: penalty, no agreement bonus
    assert ev["confidence"]["explanation"].endswith("− 20 because sources disagree.")
    assert ev["sources"][0]["score_breakdown"]["authority"] == 40

    # planner verifies the aggregator: trust floor 80, badge recorded; the conflict still counts
    v = client.post(f"/sources/{agg['id']}/verify", json={"verified_by": "A. Planner"}).json()["source"]
    assert v["trust"]["score"] == 80 and v["verified_by"] == "A. Planner"
    assert client.delete(f"/sources/{agg['id']}/verify").json()["source"]["trust"]["score"] < 40

    # revisit: planner views, organiser later changes the hours -> "changed" with a readable change line
    client.post(f"/trips/{trip_id}/viewed")
    assert client.get(f"/trips/{trip_id}/events").json()["events"][0]["trip"]["status"] == "seen"
    client.fetcher.pages[MARKET] = "Open every Saturday from 8am to 1pm at the Hermanus Cricket Club."
    upd = post_event(client, org["id"], area_id, page_url=MARKET, start_time="08:00",
                     evidence_quote="every Saturday from 8am to 1pm", **market)
    assert upd["result"] == "updated"
    client.post(f"/areas/{area_id}/match")
    row = client.get(f"/trips/{trip_id}/events?status=changed").json()["events"][0]
    assert row["trip"]["status"] == "changed" and row["trip"]["change"] == "start_time: 09:00 → 08:00"
    history = client.get(f"/events/{eid}").json()["changes"]
    assert history[0]["field"] == "start_time" and history[0]["agent"] == "finder"

    # tailor ranks; reason is mandatory
    assert client.get(f"/trip-events?trip={trip_id}").json()["needs_rank"] == 1
    bad = client.put(f"/trip-events/{trip_id}/{eid}/rank", json={"rank": 1, "reason": " "})
    assert bad.status_code == 422 and "fix" in bad.json()["detail"]
    client.put(f"/trip-events/{trip_id}/{eid}/rank", json={"rank": 1, "reason": "Relaxed market; matches their love of wine."})
    assert client.get(f"/trip-events?trip={trip_id}").json()["needs_rank"] == 0


def test_areas_are_reused_and_created_from_trips(client):
    first = make_trip(client)
    area_id = first["trip"]["area"]["id"]
    add_source(client, area_id, "Hermanus FynArts", FYNARTS, "organiser")
    client.patch(f"/areas/{area_id}", json={"status": "active"})
    # a second trip inside the area reuses it and is ready immediately
    second = make_trip(client, name="Miller family", location_name="Hermanus", radius_km=30,
                       date_from="2026-12-01", date_to="2026-12-10")
    assert second["trip"]["area"]["id"] == area_id and second["coverage"] == "ready"
    # a trip far away creates its own pending area
    far = make_trip(client, name="Newlyweds", location_name="Hoedspruit, Limpopo", radius_km=60,
                    date_from="2027-08-14", date_to="2027-08-21")
    assert far["trip"]["area"]["id"] != area_id and far["coverage"] == "pending"
    assert client.get(f"/areas/{far['trip']['area']['id']}").json()["area"]["radius_km"] == 85


def test_errors_say_how_to_fix(client):
    r = client.get("/trips/t_missing/events")
    assert r.status_code == 404 and set(r.json()["detail"]) == {"error", "fix"}
    r = client.post("/trips", json={"name": "x", "location_name": "Nowhere-ville", "date_from": "2027-01-02", "date_to": "2027-01-01"})
    assert r.status_code == 422 and set(r.json()["detail"]) == {"error", "fix"}
    r = client.post("/trips/t_x/refresh")
    assert r.status_code == 404 and "ENABLE_DEMO_ENDPOINTS" in r.json()["detail"]["fix"]


def test_recheck_reports_quotes_that_disappear(client):
    created = make_trip(client)
    area_id = created["trip"]["area"]["id"]
    fyn = add_source(client, area_id, "Hermanus FynArts", FYNARTS, "organiser")
    eid = post_event(client, fyn["id"], area_id)["event_id"]
    ok = client.post(f"/events/{eid}/recheck").json()
    assert ok["all_quotes_found"] is True and "hermanus fynarts" in ok["sources"][0]["context"]
    client.fetcher.pages[FYNARTS] = "FynArts 2027 has been postponed."
    res = client.post(f"/events/{eid}/recheck").json()
    assert res["all_quotes_found"] is False and res["sources"][0]["quote_still_on_page"] is False
    assert client.get(f"/trip-events?trip={created['trip']['id']}&needs_rank").status_code == 200


def test_audience_tags_must_be_stated_on_the_page(client):
    created = make_trip(client)
    area_id = created["trip"]["area"]["id"]
    fyn = add_source(client, area_id, "Hermanus FynArts", FYNARTS, "organiser")
    client.fetcher.pages[FYNARTS] += " A family-friendly programme."
    res = post_event(client, fyn["id"], area_id, audience_tags=["family-friendly", "adults"])
    assert res["result"] == "created" and res["dropped_tags"] == ["adults"]
    assert client.get(f"/events/{res['event_id']}").json()["event"]["tags"] == ["family-friendly"]
