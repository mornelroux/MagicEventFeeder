"""Hand-worked matching cases from docs/01-trip-event-example.md, written before the matcher.

T1: Hermanus, 10 km, 18–24 Sep 2027  -> E1, E2, E3
T2: Stanford, 25 km, 1–7 Oct 2027    -> E1, E2, E5, E6
E4 (Stanford in Bloom) matches neither: too far for T1, ends before T2.
"""
from app import db, matcher

HERMANUS = (-34.4187, 19.2345)
STANFORD = (-34.4417, 19.4589)

EVENTS = [
    # id,  name,                        kind,        lat,      lng,     start,        end
    ("E1", "Hermanus Country Market",   "recurring", -34.4150, 19.2400, "2027-01-01", "2027-12-31"),
    ("E2", "Southern right whale season", "season",  -34.4200, 19.2400, "2027-06-01", "2027-11-30"),
    ("E3", "Fernkloof Flower Show",     "run",       -34.3950, 19.2680, "2027-09-24", "2027-09-26"),
    ("E4", "Stanford in Bloom",         "run",       -34.4417, 19.4589, "2027-09-11", "2027-09-26"),
    ("E5", "Stanford Wine & Cheese",    "single",    -34.4417, 19.4589, "2027-10-02", "2027-10-02"),
    ("E6", "Hermanus Whale Festival",   "run",       -34.4187, 19.2345, "2027-10-01", "2027-10-03"),
]


def setup():
    conn = db.connect(":memory:")
    now = "2027-01-15T08:00:00Z"
    conn.execute("INSERT INTO area (id, name, lat, lng, radius_km, status, created_at) VALUES ('a1','Hermanus',?,?,75,'active',?)",
                 (*HERMANUS, now))
    for eid, name, kind, lat, lng, start, end in EVENTS:
        conn.execute(
            "INSERT INTO event (id, area_id, name, category, kind, start, end, lat, lng, status, created_at, updated_at) "
            "VALUES (?, 'a1', ?, 'festival', ?, ?, ?, ?, ?, 'active', ?, ?)",
            (eid, name, kind, start, end, lat, lng, now, now))
    for tid, (lat, lng), radius, dfrom, dto in [("T1", HERMANUS, 10, "2027-09-18", "2027-09-24"),
                                                ("T2", STANFORD, 25, "2027-10-01", "2027-10-07")]:
        conn.execute(
            "INSERT INTO trip (id, name, location_name, lat, lng, radius_km, date_from, date_to, area_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'a1', ?)", (tid, tid, tid, lat, lng, radius, dfrom, dto, now))
    return conn


def linked(conn, trip_id, include_removed=False):
    q = "SELECT event_id, status FROM trip_event WHERE trip_id = ?"
    rows = dict(conn.execute(q, (trip_id,)).fetchall())
    return {e: s for e, s in rows.items() if include_removed or s != "removed"}


def test_first_match_worked_by_hand():
    conn = setup()
    matcher.match_trip(conn, "T1", now="2027-01-15T08:00:00Z")
    matcher.match_trip(conn, "T2", now="2027-01-15T08:00:00Z")
    assert set(linked(conn, "T1")) == {"E1", "E2", "E3"}
    assert set(linked(conn, "T2")) == {"E1", "E2", "E5", "E6"}
    assert all(s == "new" for s in linked(conn, "T1").values())
    # shared events are stored once and linked twice
    assert conn.execute("SELECT count(*) FROM trip_event WHERE event_id = 'E1'").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM event").fetchone()[0] == 6


def test_revisit_shows_changed_and_removed():
    conn = setup()
    matcher.match_trip(conn, "T2", now="2027-01-15T08:00:00Z")
    matcher.mark_viewed(conn, "T2", now="2027-01-15T09:00:00Z")
    assert set(linked(conn, "T2").values()) == {"seen"}

    # May 2027: Whale Festival confirmed (a field changes), Wine & Cheese moves to 9 Oct (after the trip)
    later = "2027-05-10T08:00:00Z"
    conn.execute("UPDATE event SET start_time = '10:00', updated_at = ? WHERE id = 'E6'", (later,))
    conn.execute("INSERT INTO event_change (event_id, changed_at, field, old, new) VALUES ('E6', ?, 'start_time', NULL, '10:00')", (later,))
    conn.execute("UPDATE event SET start = '2027-10-09', end = '2027-10-09', updated_at = ? WHERE id = 'E5'", (later,))
    conn.execute("INSERT INTO event_change (event_id, changed_at, field, old, new) VALUES ('E5', ?, 'start', '2027-10-02', '2027-10-09')", (later,))

    matcher.match_trip(conn, "T2", now="2027-05-10T09:00:00Z")
    status = linked(conn, "T2", include_removed=True)
    assert status == {"E1": "seen", "E2": "seen", "E5": "removed", "E6": "changed"}

    # viewing clears removed links and resets changed to seen
    matcher.mark_viewed(conn, "T2", now="2027-05-10T10:00:00Z")
    assert linked(conn, "T2", include_removed=True) == {"E1": "seen", "E2": "seen", "E6": "seen"}


def test_inactive_and_merged_events_are_not_matched():
    conn = setup()
    conn.execute("UPDATE event SET status = 'inactive' WHERE id = 'E3'")
    conn.execute("UPDATE event SET merged_into = 'E6' WHERE id = 'E2'")
    matcher.match_trip(conn, "T1", now="2027-01-15T08:00:00Z")
    assert set(linked(conn, "T1")) == {"E1"}


def test_event_matches_any_trip_is_the_storage_rule():
    conn = setup()
    # 2027-08-01 at Hermanus: inside no trip's dates -> not storable
    assert not matcher.matches_any_trip(conn, "a1", -34.4187, 19.2345, "2027-08-01", "2027-08-01")
    # 2027-09-20 at Hermanus: inside T1
    assert matcher.matches_any_trip(conn, "a1", -34.4187, 19.2345, "2027-09-20", "2027-09-20")
    # 2027-09-20 at Stanford: T1 dates but 21 km away (> 10 km), and outside T2 dates
    assert not matcher.matches_any_trip(conn, "a1", *STANFORD, "2027-09-20", "2027-09-20")
