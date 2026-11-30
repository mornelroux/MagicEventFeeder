"""The evaluator itself: matching rules, negatives, field checks, one-to-one assignment."""
import json
from pathlib import Path

from app import db
from app.eval import evaluate

GOLDEN = json.loads((Path(__file__).parent / "golden" / "hermanus.json").read_text())
NOW = "2026-11-30T08:00:00Z"


def store(conn, eid, name, kind, category, start, end, town="Hermanus", status="active", precision="day"):
    conn.execute("INSERT INTO event (id, area_id, name, category, kind, start, end, town, date_precision, status, created_at, updated_at) "
                 "VALUES (?, 'a1', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (eid, name, category, kind, start, end, town, precision, status, NOW, NOW))


def setup():
    conn = db.connect(":memory:")
    conn.execute("INSERT INTO area (id, name, lat, lng, radius_km, status, created_at) VALUES ('a1', 'Hermanus', -34.4, 19.2, 75, 'active', ?)", (NOW,))
    return conn


def test_golden_file_is_well_formed():
    ids = [g["id"] for g in GOLDEN["events"]]
    assert len(ids) == len(set(ids))
    for g in GOLDEN["events"]:
        assert g["expect"] in ("present", "absent") and g["source"] in GOLDEN["sources"]
        if g["expect"] == "present":
            assert all(w in GOLDEN["windows"] for w in g["windows"]) and g["kind"] and g["category"]


def test_matching_negatives_and_field_errors():
    conn = setup()
    store(conn, "e1", "Stanford 100 Miler", "single", "fitness", "2026-12-05", "2026-12-05", "Stanford")
    store(conn, "e2", "Hawston Sea Festival", "single", "festival", "2026-12-06", "2026-12-06", "Hawston")  # wrong date
    store(conn, "e3", "ParkRun (Harold Porter Betty’s Bay)", "recurring", "fitness", "2026-12-01", "2026-12-10", "Betty's Bay")
    store(conn, "e4", "Christmas Lights Campaign", "single", "festival", "2026-12-01", "2026-12-31", "Stanford", precision="month")
    store(conn, "e5", "Trans Agulhas Boat Race", "single", "sport", "2026-12-31", "2026-12-31", "Gansbaai", status="inactive")
    store(conn, "e6", "Mystery Gala", "single", "arts", "2026-12-03", "2026-12-03")
    res = evaluate(conn, GOLDEN, "a1")
    rows = {r["id"]: r for r in res["rows"]}

    assert rows["G01"]["found"] and not rows["G01"]["problems"]
    assert rows["G02"]["found"] and "dates" in rows["G02"]["problems"][0]
    assert rows["G08"]["found"]                       # curly apostrophe and brackets don't block the match
    assert not rows["G09"]["found"]                   # a different parkrun venue is not a match
    assert rows["G05"]["found"] and not rows["G04"]["found"]  # Campaign (Stanford) must not count as Festival (Gansbaai)
    assert res["false_inclusions"] == 1               # stored at all, even inactive, breaks the storage rule
    assert [u["name"] for u in res["unexpected"]] == ["Mystery Gala"]
    assert res["recall"] == {"found": 4, "expected": 15}
