"""Seed the demo: the three persona trips from docs/02 §6, created through the Planner API rules.

    python -m app.seed                 # trips only (the Source Scout finds sources)
    python -m app.seed --sources       # also add Hermanus sources from the research pass in docs/research/03

Coordinates are given so seeding needs no geocoding calls.
"""
import argparse
import os

from fastapi.testclient import TestClient

TRIPS = [
    {"name": "Weber · wine and birding", "organizer": "A. Planner", "age_group": "60+",
     "description": "Retired couple from Germany, late 60s. Love wine and birding. Prefer a relaxed pace.",
     "location_name": "Hermanus, Western Cape", "lat": -34.4187, "lng": 19.2345, "radius_km": 50,
     "date_from": "2027-06-20", "date_to": "2027-07-05"},
    {"name": "Miller family · first Cape trip", "organizer": "A. Planner", "age_group": "Family, young children",
     "description": "Family from the USA with two children under 5.",
     "location_name": "Hermanus, Western Cape", "lat": -34.4187, "lng": 19.2345, "radius_km": 50,
     "date_from": "2026-12-01", "date_to": "2026-12-10"},
    {"name": "Newlyweds · bush and adventure", "organizer": "A. Planner", "age_group": "25–30",
     "description": "Recently married couple, late 20s, adventurous, active.",
     "location_name": "Hoedspruit, Limpopo", "lat": -24.355, "lng": 30.968, "radius_km": 60,
     "date_from": "2027-08-14", "date_to": "2027-08-21"},
]

# Organiser and official sources confirmed by the research pass (docs/research/03-hermanus-sources.md).
HERMANUS_SOURCES = [
    {"name": "Hermanus FynArts", "url": "https://www.hermanusfynarts.co.za/", "kind": "organiser",
     "evidence": {"authority": "Festival's own domain", "freshness": {"upcoming_count": 3},
                  "corroboration": [{"event": "FynArts 2026", "other_url": "https://whalecoast.info/"}]}},
    {"name": "Hermanus Whale Festival", "url": "https://www.hermanuswhalefestival.co.za/", "kind": "organiser",
     "evidence": {"authority": "Festival's own domain", "freshness": {"upcoming_count": 1},
                  "corroboration": [{"event": "Whale Festival 2026", "other_url": "https://whalecoast.info/"}]}},
    {"name": "Hermanus Country Market", "url": "https://hermanuscountrymarket.co.za/", "kind": "organiser",
     "evidence": {"authority": "Market's own domain", "freshness": {"upcoming_count": 3}, "corroboration": []}},
    {"name": "Cape Whale Coast Events 2026 (Overstrand)",
     "url": "https://whalecoast.info/wp-content/uploads/2022/06/OM-Cape-Whale-Coast-Events-070826-1-1.pdf", "kind": "official",
     "evidence": {"authority": "Overstrand municipal tourism annual events sheet", "freshness": {"upcoming_count": 3},
                  "corroboration": [{"event": "FynArts 2026", "other_url": "https://www.hermanusfynarts.co.za/"},
                                    {"event": "Whale Festival 2026", "other_url": "https://www.hermanuswhalefestival.co.za/"}]}},
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", action="store_true")
    args = ap.parse_args(argv)
    from app.main import app  # uses EVENT_FEED_DB
    client = TestClient(app)
    existing = {t["name"] for t in client.get("/trips").json()["trips"]}
    hermanus_area = None
    for trip in TRIPS:
        if trip["name"] in existing:
            print(f"exists  {trip['name']}")
            continue
        res = client.post("/trips", json=trip).json()
        print(f"created {res['trip']['name']} -> area {res['trip']['area']['id']} ({res['coverage']})")
    for t in client.get("/trips").json()["trips"]:
        if t["location_name"].startswith("Hermanus"):
            hermanus_area = t["area"]["id"]
    if args.sources and hermanus_area:
        for src in HERMANUS_SOURCES:
            r = client.post("/sources", json={"area_id": hermanus_area, **src}).json()
            s = r["source"]
            print(f"source  {s['name']}: {r['result']}, trust {s['trust']['score']} ({s['trust']['band']})"
                  + (f", EXCLUDED: {s['excluded_reason']}" if s["excluded"] else ""))
        client.patch(f"/areas/{hermanus_area}", json={"status": "active"})
    print(f"database: {os.environ.get('EVENT_FEED_DB', 'data/events.db')}")


if __name__ == "__main__":
    main()
