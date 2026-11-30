"""Trip Matcher: one query per trip. An event belongs to a trip when it is inside the trip's
radius AND its dates overlap the trip's dates (docs/01). Plain code, no LLM.

Cost: an indexed range scan on (area_id, start, end), then a distance check on the k
candidates: O(log n + k) per trip.
"""
import sqlite3

from .geo import haversine_km

ACTIVE_EVENTS = "status = 'active' AND merged_into IS NULL AND lat IS NOT NULL"


def _candidates(conn: sqlite3.Connection, trip: sqlite3.Row) -> set[str]:
    rows = conn.execute(
        f"SELECT id, lat, lng FROM event WHERE area_id = ? AND {ACTIVE_EVENTS} AND start <= ? AND end >= ?",
        (trip["area_id"], trip["date_to"], trip["date_from"])).fetchall()
    return {r["id"] for r in rows if haversine_km(trip["lat"], trip["lng"], r["lat"], r["lng"]) <= trip["radius_km"]}


def match_trip(conn: sqlite3.Connection, trip_id: str, now: str) -> dict:
    trip = conn.execute("SELECT * FROM trip WHERE id = ?", (trip_id,)).fetchone()
    if trip is None or trip["area_id"] is None:
        return {"trip_id": trip_id, "new": 0, "changed": 0, "removed": 0}
    found = _candidates(conn, trip)
    existing = {r["event_id"]: r for r in conn.execute("SELECT * FROM trip_event WHERE trip_id = ?", (trip_id,))}
    summary = {"trip_id": trip_id, "new": 0, "changed": 0, "removed": 0}

    for event_id in found:
        row = existing.get(event_id)
        if row is None or row["status"] == "removed":
            conn.execute(
                "INSERT INTO trip_event (trip_id, event_id, status, needs_rank, first_matched_at, last_matched_at) "
                "VALUES (?, ?, 'new', 1, ?, ?) ON CONFLICT (trip_id, event_id) DO UPDATE SET "
                "status = 'new', needs_rank = 1, last_matched_at = excluded.last_matched_at",
                (trip_id, event_id, now, now))
            summary["new"] += 1
            continue
        changed = conn.execute("SELECT 1 FROM event_change WHERE event_id = ? AND changed_at > ? LIMIT 1",
                               (event_id, row["last_matched_at"])).fetchone()
        if changed:
            # a new event that changes before it is viewed stays "new"
            status = "new" if row["status"] == "new" else "changed"
            conn.execute("UPDATE trip_event SET status = ?, needs_rank = 1, last_matched_at = ? WHERE trip_id = ? AND event_id = ?",
                         (status, now, trip_id, event_id))
            summary["changed"] += status == "changed"
        else:
            conn.execute("UPDATE trip_event SET last_matched_at = ? WHERE trip_id = ? AND event_id = ?", (now, trip_id, event_id))

    for event_id, row in existing.items():
        if event_id not in found and row["status"] != "removed":
            conn.execute("UPDATE trip_event SET status = 'removed', last_matched_at = ? WHERE trip_id = ? AND event_id = ?",
                         (now, trip_id, event_id))
            summary["removed"] += 1
    return summary


def match_area(conn: sqlite3.Connection, area_id: str, now: str) -> list[dict]:
    trips = conn.execute("SELECT id FROM trip WHERE area_id = ?", (area_id,)).fetchall()
    return [match_trip(conn, t["id"], now) for t in trips]


def mark_viewed(conn: sqlite3.Connection, trip_id: str, now: str) -> None:
    conn.execute("DELETE FROM trip_event WHERE trip_id = ? AND status = 'removed'", (trip_id,))
    conn.execute("UPDATE trip_event SET status = 'seen' WHERE trip_id = ? AND status IN ('new', 'changed')", (trip_id,))
    conn.execute("UPDATE trip SET last_viewed_at = ? WHERE id = ?", (now, trip_id))


def matches_any_trip(conn: sqlite3.Connection, area_id: str, lat: float, lng: float, start: str, end: str) -> bool:
    """The storage rule: keep an event only if it matches at least one trip in its area."""
    trips = conn.execute("SELECT lat, lng, radius_km FROM trip WHERE area_id = ? AND date_from <= ? AND date_to >= ?",
                         (area_id, end, start)).fetchall()
    return any(haversine_km(t["lat"], t["lng"], lat, lng) <= t["radius_km"] for t in trips)
