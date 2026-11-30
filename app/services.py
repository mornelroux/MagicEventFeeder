"""Business rules behind both APIs. Every write goes through here, so the rules live in one place."""
import json
import re
import secrets
import sqlite3
from datetime import date
from typing import Callable
from urllib.parse import urlsplit

from rapidfuzz import fuzz

from . import matcher
from .checks import PRECEDENCE, PageFetcher, normalize, quote_context, quote_on_page, validate_dates
from .geo import circle_contains, haversine_km
from .scoring import band, event_confidence, score_source

CATEGORIES = {"festival", "sport", "food_wine", "arts", "nature", "fitness"}
KINDS = {"single", "recurring", "run", "season"}
AREA_MARGIN_KM = 25  # a new area extends this far beyond the trip that created it (docs/02 §5)
COMPARED_FIELDS = ["start", "end", "start_time", "date_precision", "recurrence", "venue",
                   "price_type", "price_min", "price_max", "price_note", "booking_url"]
CONFLICT_FIELDS = {"start", "end", "start_time", "price_type", "price_min", "price_max"}

Geocoder = Callable[[str | None, str | None], tuple[float, float, str] | None]
RobotsChecker = Callable[[str], tuple[bool, str]]


class ApiError(Exception):
    def __init__(self, status: int, error: str, fix: str):
        super().__init__(error)
        self.status, self.error, self.fix = status, error, fix


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(4)}"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "area"


def _row(conn, sql, args=()) -> sqlite3.Row | None:
    return conn.execute(sql, args).fetchone()


def _require(row, what: str, ident: str):
    if row is None:
        raise ApiError(404, f"{what} {ident} not found", f"List {what}s first and use an id from that list.")
    return row


# ---------------------------------------------------------------- trips and coverage

def _area_for_trip(conn, lat: float, lng: float, radius: float, location_name: str, now: str) -> sqlite3.Row:
    """Reuse an area whose circle contains the trip's circle; otherwise create a pending one."""
    for area in conn.execute("SELECT * FROM area"):
        if circle_contains(area["lat"], area["lng"], area["radius_km"], lat, lng, radius):
            if area["status"] == "dormant":
                conn.execute("UPDATE area SET status = 'active' WHERE id = ?", (area["id"],))
            return _row(conn, "SELECT * FROM area WHERE id = ?", (area["id"],))
    area_id = f"a_{slug(location_name)}"
    if _row(conn, "SELECT 1 FROM area WHERE id = ?", (area_id,)):
        area_id = f"{area_id}-{secrets.token_hex(2)}"
    conn.execute("INSERT INTO area (id, name, lat, lng, radius_km, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                 (area_id, location_name, lat, lng, radius + AREA_MARGIN_KM, now))
    return _row(conn, "SELECT * FROM area WHERE id = ?", (area_id,))


def _coverage(conn, area_id: str) -> str:
    area = _row(conn, "SELECT status FROM area WHERE id = ?", (area_id,))
    sources = _row(conn, "SELECT count(*) n FROM source WHERE (area_id = ? OR scope = 'national') AND excluded = 0", (area_id,))["n"]
    return "ready" if area and area["status"] == "active" and sources > 0 else "pending"


def trip_summary(conn, trip_id: str) -> dict:
    t = _require(_row(conn, "SELECT * FROM trip WHERE id = ?", (trip_id,)), "trip", trip_id)
    area = _row(conn, "SELECT * FROM area WHERE id = ?", (t["area_id"],))
    counts = _row(conn, "SELECT count(*) events, sum(status = 'new') new, sum(status = 'changed') changed "
                        "FROM trip_event WHERE trip_id = ? AND status != 'removed'", (trip_id,))
    area_info = None
    if area:
        n_sources = _row(conn, "SELECT count(*) n FROM source WHERE (area_id = ? OR scope = 'national') AND excluded = 0",
                         (area["id"],))["n"]
        last_run = _row(conn, "SELECT max(es.read_at) m FROM event_source es JOIN event e ON e.id = es.event_id WHERE e.area_id = ?",
                        (area["id"],))["m"]
        area_info = {"id": area["id"], "name": area["name"], "status": area["status"], "sources": n_sources, "last_run_at": last_run}
    return {
        "id": t["id"], "name": t["name"], "organizer": t["organizer"], "description": t["description"],
        "age_group": t["age_group"], "location_name": t["location_name"], "lat": t["lat"], "lng": t["lng"],
        "radius_km": t["radius_km"], "date_from": t["date_from"], "date_to": t["date_to"],
        "last_viewed_at": t["last_viewed_at"], "area": area_info,
        "coverage": _coverage(conn, t["area_id"]) if t["area_id"] else "pending",
        "counts": {"events": counts["events"] or 0, "new": counts["new"] or 0, "changed": counts["changed"] or 0},
    }


def _locate(data: dict, geocoder: Geocoder) -> tuple[float, float]:
    if data.get("lat") is not None and data.get("lng") is not None:
        return float(data["lat"]), float(data["lng"])
    hit = geocoder(None, data["location_name"])
    if not hit:
        raise ApiError(422, f"Could not find '{data['location_name']}' on the map",
                       "Use a town and province, e.g. 'Hermanus, Western Cape', or send lat and lng.")
    return hit[0], hit[1]


def create_trip(conn, data: dict, geocoder: Geocoder, now: str) -> dict:
    if data["date_from"] > data["date_to"]:
        raise ApiError(422, "date_from is after date_to", "Swap the dates so the trip starts before it ends.")
    lat, lng = _locate(data, geocoder)
    area = _area_for_trip(conn, lat, lng, data["radius_km"], data["location_name"], now)
    trip_id = new_id("t")
    conn.execute(
        "INSERT INTO trip (id, name, organizer, description, age_group, location_name, lat, lng, radius_km, date_from, date_to, "
        "area_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (trip_id, data["name"], data.get("organizer"), data.get("description"), data.get("age_group"), data["location_name"],
         lat, lng, data["radius_km"], data["date_from"], data["date_to"], area["id"], now))
    matcher.match_trip(conn, trip_id, now)
    summary = trip_summary(conn, trip_id)
    return {"trip": summary, "coverage": summary["coverage"]}


def update_trip(conn, trip_id: str, data: dict, geocoder: Geocoder, now: str) -> dict:
    t = dict(_require(_row(conn, "SELECT * FROM trip WHERE id = ?", (trip_id,)), "trip", trip_id))
    moved = any(k in data for k in ("location_name", "lat", "lng", "radius_km"))
    t.update({k: v for k, v in data.items() if v is not None})
    if t["date_from"] > t["date_to"]:
        raise ApiError(422, "date_from is after date_to", "Swap the dates so the trip starts before it ends.")
    if moved:
        if "location_name" in data and "lat" not in data:
            t["lat"] = t["lng"] = None
        t["lat"], t["lng"] = _locate(t, geocoder)
        t["area_id"] = _area_for_trip(conn, t["lat"], t["lng"], t["radius_km"], t["location_name"], now)["id"]
    conn.execute("UPDATE trip SET name=?, organizer=?, description=?, age_group=?, location_name=?, lat=?, lng=?, radius_km=?, "
                 "date_from=?, date_to=?, area_id=? WHERE id=?",
                 (t["name"], t["organizer"], t["description"], t["age_group"], t["location_name"], t["lat"], t["lng"],
                  t["radius_km"], t["date_from"], t["date_to"], t["area_id"], trip_id))
    matcher.match_trip(conn, trip_id, now)
    summary = trip_summary(conn, trip_id)
    return {"trip": summary, "coverage": summary["coverage"]}


# ---------------------------------------------------------------- reading events

def _source_json(row, quote=None, page_url=None, read_at=None, breakdown=False) -> dict:
    out = {"id": row["id"], "name": row["name"], "url": row["url"], "kind": row["kind"], "scope": row["scope"],
           "trust": {"score": row["trust_score"], "band": band(row["trust_score"])},
           "verified_by": row["planner_verified_by"], "verified_at": row["planner_verified_at"],
           "excluded": bool(row["excluded"]), "excluded_reason": row["excluded_reason"]}
    if quote is not None:
        out.update({"quote": quote, "page_url": page_url, "read_at": read_at})
    if breakdown:
        b = json.loads(row["score_breakdown_json"] or "{}")
        out["score_breakdown"] = {k: b.get(k, 0) for k in ("authority", "freshness", "corroboration", "extraction")}
        if "raised_by_verification_from" in b:
            out["score_breakdown"]["raised_by_verification_from"] = b["raised_by_verification_from"]
    return out


def _event_json(conn, e: sqlite3.Row, trip: sqlite3.Row | None = None, detail: str = "full", breakdown: bool = False) -> dict:
    sources = [
        _source_json(r, r["evidence_quote"], r["page_url"], r["read_at"], breakdown)
        for r in conn.execute("SELECT s.*, es.evidence_quote, es.page_url, es.read_at FROM event_source es "
                              "JOIN source s ON s.id = es.source_id WHERE es.event_id = ? ORDER BY s.trust_score DESC", (e["id"],))
    ]
    out = {
        "id": e["id"], "name": e["name"], "summary": e["summary"], "category": e["category"], "kind": e["kind"],
        "start": e["start"], "end": e["end"], "start_time": e["start_time"], "date_precision": e["date_precision"],
        "recurrence": e["recurrence"], "venue": e["venue"], "town": e["town"], "location_precision": e["location_precision"],
        "tags": json.loads(e["tags_json"] or "[]"),
        "price": {"type": e["price_type"], "min": e["price_min"], "max": e["price_max"], "note": e["price_note"],
                  "booking_url": e["booking_url"]},
        "confidence": {"score": e["confidence"], "band": band(e["confidence"]), "explanation": _explain(sources, e["conflict_note"])},
        "event_status": e["status"], "conflict_note": e["conflict_note"], "last_verified": e["last_verified"],
        "distance_km": None, "trip": None, "sources": sources,
    }
    if trip is not None:
        if e["lat"] is not None:
            out["distance_km"] = round(haversine_km(trip["lat"], trip["lng"], e["lat"], e["lng"]), 1)
        link = _row(conn, "SELECT * FROM trip_event WHERE trip_id = ? AND event_id = ?", (trip["id"], e["id"]))
        if link:
            change = None
            if link["status"] == "changed":
                c = _row(conn, "SELECT field, old, new FROM event_change WHERE event_id = ? AND changed_at > ? "
                               "AND field NOT IN ('created', 'note') ORDER BY changed_at DESC, id DESC LIMIT 1",
                         (e["id"], trip["last_viewed_at"] or ""))
                change = f"{c['field']}: {c['old'] or '—'} → {c['new'] or '—'}" if c else None
            total = _row(conn, "SELECT count(*) n FROM trip_event WHERE trip_id = ? AND status != 'removed'", (trip["id"],))["n"]
            out["trip"] = {"rank": link["rank"], "rank_total": total, "rank_reason": link["rank_reason"],
                           "suitability": link["suitability"], "status": link["status"], "change": change}
    if detail == "concise":
        out.pop("summary")
        for s in out["sources"]:
            s.pop("quote", None)
            s.pop("page_url", None)
    return out


def _explain(sources: list[dict], conflict_note: str | None) -> str:
    """Plain-language version of scoring.event_confidence, for planners."""
    if not sources:
        return "No source backs this event yet."
    best = max(sources, key=lambda s: s["trust"]["score"])
    text = f"Best source {best['trust']['score']} ({best['kind']}: {best['name']})"
    if conflict_note:
        return text + " − 20 because sources disagree."
    if len({urlsplit(s.get("page_url") or s["url"]).netloc.removeprefix("www.") for s in sources}) >= 2:
        return text + " + 10 because a second independent source agrees."
    return text + "."


def trip_events(conn, trip_id: str, status: list[str] | None, min_confidence: int | None, category: str | None,
                detail: str) -> dict:
    trip = _require(_row(conn, "SELECT * FROM trip WHERE id = ?", (trip_id,)), "trip", trip_id)
    rows = conn.execute("SELECT e.*, te.rank AS te_rank, te.status AS te_status FROM trip_event te JOIN event e ON e.id = te.event_id "
                        "WHERE te.trip_id = ?", (trip_id,)).fetchall()
    events = []
    for r in rows:
        if status and r["te_status"] not in status:
            continue
        if min_confidence is not None and r["confidence"] < min_confidence:
            continue
        if category and r["category"] != category:
            continue
        events.append(_event_json(conn, r, trip, detail))
    events.sort(key=lambda ev: (ev["trip"]["rank"] is None, ev["trip"]["rank"] or 0, ev["start"]))
    return {"trip": trip_summary(conn, trip_id), "events": events}


def event_detail(conn, event_id: str, trip_id: str | None) -> dict:
    e = _require(_row(conn, "SELECT * FROM event WHERE id = ?", (event_id,)), "event", event_id)
    trip = _row(conn, "SELECT * FROM trip WHERE id = ?", (trip_id,)) if trip_id else None
    changes = [
        {"changed_at": c["changed_at"], "field": c["field"], "old": c["old"], "new": c["new"],
         "source_name": c["source_name"], "agent": c["agent"]}
        for c in conn.execute("SELECT ec.*, s.name AS source_name FROM event_change ec LEFT JOIN source s ON s.id = ec.source_id "
                              "WHERE ec.event_id = ? ORDER BY ec.changed_at DESC, ec.id DESC", (event_id,))
    ]
    return {"event": _event_json(conn, e, trip, "full", breakdown=True), "changes": changes,
            "trip_summary": trip_summary(conn, trip["id"]) if trip else None}


# ---------------------------------------------------------------- scores

def rescore_source(conn, source_id: str) -> None:
    s = _row(conn, "SELECT * FROM source WHERE id = ?", (source_id,))
    stats = json.loads(s["score_breakdown_json"] or "{}")
    score, breakdown = score_source(s["kind"], json.loads(s["evidence_json"] or "{}"), stats, bool(s["planner_verified_by"]))
    conn.execute("UPDATE source SET trust_score = ?, score_breakdown_json = ? WHERE id = ?", (score, json.dumps(breakdown), source_id))
    for r in conn.execute("SELECT event_id FROM event_source WHERE source_id = ?", (source_id,)).fetchall():
        recompute_confidence(conn, r["event_id"])


def recompute_confidence(conn, event_id: str) -> None:
    srcs = [(r["trust_score"], r["url"]) for r in conn.execute(
        "SELECT s.trust_score, es.page_url AS url FROM event_source es JOIN source s ON s.id = es.source_id WHERE es.event_id = ?",
        (event_id,))]
    conflict = _row(conn, "SELECT conflict_note FROM event WHERE id = ?", (event_id,))["conflict_note"]
    conn.execute("UPDATE event SET confidence = ? WHERE id = ?", (event_confidence(srcs, bool(conflict)), event_id))


def _bump_stat(conn, source_id: str, key: str) -> None:
    s = _row(conn, "SELECT score_breakdown_json FROM source WHERE id = ?", (source_id,))
    stats = json.loads(s["score_breakdown_json"] or "{}")
    stats[key] = int(stats.get(key, 0)) + 1
    conn.execute("UPDATE source SET score_breakdown_json = ? WHERE id = ?", (json.dumps(stats), source_id))
    rescore_source(conn, source_id)


# ---------------------------------------------------------------- sources

def create_source(conn, data: dict, robots: RobotsChecker, now: str) -> dict:
    if data["kind"] not in PRECEDENCE:
        raise ApiError(422, f"Unknown source kind '{data['kind']}'", f"Use one of: {', '.join(PRECEDENCE)}.")
    scope = data.get("scope", "area")
    area_id = data.get("area_id") if scope == "area" else None
    if scope == "area":
        _require(_row(conn, "SELECT 1 FROM area WHERE id = ?", (area_id,)), "area", str(area_id))
    dup = _row(conn, "SELECT * FROM source WHERE url = ? AND (area_id IS ? OR scope = 'national')", (data["url"], area_id))
    if dup:
        return {"source": _source_json(dup, breakdown=True), "result": "duplicate"}
    allowed, robots_url = robots(data["url"])
    evidence = dict(data.get("evidence") or {})
    evidence["robots_checked_by_server"] = {"url": robots_url, "allowed": allowed}
    excluded = bool(data.get("excluded")) or not allowed
    reason = data.get("excluded_reason") or (None if allowed else f"robots.txt at {robots_url} disallows our agents")
    source_id = new_id("s")
    conn.execute("INSERT INTO source (id, area_id, scope, name, url, kind, evidence_json, excluded, excluded_reason, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (source_id, area_id, scope, data["name"], data["url"], data["kind"], json.dumps(evidence), int(excluded), reason, now))
    rescore_source(conn, source_id)
    return {"source": _source_json(_row(conn, "SELECT * FROM source WHERE id = ?", (source_id,)), breakdown=True), "result": "created"}


def list_sources(conn, area_id: str | None, scope: str | None) -> list[dict]:
    if scope == "national":
        rows = conn.execute("SELECT * FROM source WHERE scope = 'national' ORDER BY trust_score DESC")
    elif area_id:
        rows = conn.execute("SELECT * FROM source WHERE area_id = ? OR scope = 'national' ORDER BY trust_score DESC", (area_id,))
    else:
        rows = conn.execute("SELECT * FROM source ORDER BY trust_score DESC")
    return [_source_json(r, breakdown=True) for r in rows]


def verify_source(conn, source_id: str, verified_by: str | None, now: str) -> dict:
    _require(_row(conn, "SELECT 1 FROM source WHERE id = ?", (source_id,)), "source", source_id)
    conn.execute("UPDATE source SET planner_verified_by = ?, planner_verified_at = ? WHERE id = ?",
                 (verified_by, now if verified_by else None, source_id))
    rescore_source(conn, source_id)
    return {"source": _source_json(_row(conn, "SELECT * FROM source WHERE id = ?", (source_id,)), breakdown=True)}


def page_check(conn, source_id: str, page_url: str | None, fetcher: PageFetcher) -> dict:
    s = _require(_row(conn, "SELECT * FROM source WHERE id = ?", (source_id,)), "source", source_id)
    try:
        page = fetcher.fetch(page_url or s["url"])
    except Exception as exc:  # noqa: BLE001 - report any fetch failure to the agent
        raise ApiError(422, f"Could not read {page_url or s['url']}: {exc}", "Check the URL; skip this source if it stays down.")
    result = "unchanged" if s["last_content_hash"] == page.content_hash else "changed"
    if (page_url or s["url"]) == s["url"]:
        conn.execute("UPDATE source SET last_content_hash = ? WHERE id = ?", (page.content_hash, source_id))
    return {"result": result}


# ---------------------------------------------------------------- ingesting events (POST /events)

def _reject(conn, source_id: str | None, reason: str, detail: str = "") -> dict:
    if source_id and _row(conn, "SELECT 1 FROM source WHERE id = ?", (source_id,)):
        _bump_stat(conn, source_id, "rejected")
    return {"result": "rejected", "reason": reason, "detail": detail, "event_id": None}


def _log(conn, event_id, field, old, new, now, source_id=None, agent=None):
    conn.execute("INSERT INTO event_change (event_id, changed_at, field, old, new, source_id, agent) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (event_id, now, field, None if old is None else str(old), None if new is None else str(new), source_id, agent))


def _find_duplicate(conn, area_id, name, kind, lat, lng, start, end) -> sqlite3.Row | None:
    # Recurring events and seasons are stored once per area and widened to cover new trip windows,
    # so they match on name and place regardless of dates.
    if kind in ("recurring", "season"):
        rows = conn.execute("SELECT * FROM event WHERE area_id = ? AND merged_into IS NULL AND kind = ?", (area_id, kind))
    else:
        rows = conn.execute("SELECT * FROM event WHERE area_id = ? AND merged_into IS NULL AND start <= ? AND end >= ?",
                            (area_id, end, start))
    for e in rows:
        if fuzz.token_set_ratio(name.lower(), e["name"].lower()) >= 85 and (
                e["lat"] is None or haversine_km(lat, lng, e["lat"], e["lng"]) <= 3):
            return e
    return None


def ingest_event(conn, d: dict, meta: dict, fetcher: PageFetcher, geocoder: Geocoder, now: str, today: date) -> dict:
    agent = meta.get("agent")
    source = _row(conn, "SELECT * FROM source WHERE id = ?", (d.get("source_id"),))
    if source is None:
        raise ApiError(404, f"source {d.get('source_id')} not found", "POST /sources first, then use the returned id.")
    area = _require(_row(conn, "SELECT * FROM area WHERE id = ?", (d.get("area_id"),)), "area", str(d.get("area_id")))
    if source["excluded"]:
        return _reject(conn, None, "source_excluded", source["excluded_reason"] or "")
    if d.get("category") not in CATEGORIES:
        return _reject(conn, source["id"], "out_of_scope", f"category must be one of {sorted(CATEGORIES)}")
    if d.get("kind") not in KINDS:
        return _reject(conn, source["id"], "date_invalid", f"kind must be one of {sorted(KINDS)}")
    if d.get("price_type", "unknown") not in ("free", "paid", "unknown"):
        d["price_type"] = "unknown"
    bad = validate_dates(d.get("start"), d.get("end"), today)
    if bad:
        return _reject(conn, source["id"], bad, f"start={d.get('start')} end={d.get('end')}")
    try:
        page = fetcher.fetch(d["page_url"])
    except Exception as exc:  # noqa: BLE001
        return _reject(conn, None, "page_unreachable", str(exc))
    if not quote_on_page(d.get("evidence_quote") or "", page.text):
        return _reject(conn, source["id"], "quote_not_on_page", "Copy the quote character for character from the page.")
    loc = geocoder(d.get("venue"), d.get("town"))
    if not loc:
        return _reject(conn, source["id"], "geocode_failed", "Send the venue and town as written on the page.")
    lat, lng, precision = loc
    # Audience tags must be stated by the page, not inferred (principle 2): keep only tags found in the page text.
    tags = [t for t in (d.get("audience_tags") or []) if isinstance(t, str) and len(t.strip()) >= 2]
    page_norm = normalize(page.text)
    d["audience_tags"] = [t for t in tags if normalize(t) in page_norm]
    dropped_tags = [t for t in tags if t not in d["audience_tags"]]
    if not matcher.matches_any_trip(conn, area["id"], lat, lng, d["start"], d["end"]):
        return _reject(conn, None, "outside_windows", "No trip in this area covers this place and these dates.")

    incoming = {f: d.get(f) for f in COMPARED_FIELDS}
    incoming["date_precision"] = incoming["date_precision"] or "day"
    dup = _find_duplicate(conn, area["id"], d["name"], d["kind"], lat, lng, d["start"], d["end"])
    if dup is not None and dup["kind"] in ("recurring", "season"):
        incoming["start"] = min(dup["start"], d["start"])
        incoming["end"] = max(dup["end"], d["end"])
    if dup is None:
        event_id = new_id("e")
        conn.execute(
            "INSERT INTO event (id, area_id, name, summary, category, tags_json, kind, start, end, start_time, date_precision, "
            "recurrence, venue, town, lat, lng, location_precision, price_type, price_min, price_max, price_note, booking_url, "
            "status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unverified', ?, ?)",
            (event_id, area["id"], d["name"], d.get("summary"), d["category"], json.dumps(d.get("audience_tags") or []), d["kind"],
             d["start"], d["end"], d.get("start_time"), incoming["date_precision"], d.get("recurrence"), d.get("venue"), d.get("town"),
             lat, lng, precision, d.get("price_type", "unknown"), d.get("price_min"), d.get("price_max"), d.get("price_note"),
             d.get("booking_url"), now, now))
        _link_source(conn, event_id, source["id"], d, meta, now)
        _log(conn, event_id, "created", None, d["name"], now, source["id"], agent)
        if d.get("notes"):
            _log(conn, event_id, "note", None, d["notes"], now, source["id"], agent)
        _bump_stat(conn, source["id"], "accepted")
        return {"result": "created", "reason": None, "event_id": event_id, "dropped_tags": dropped_tags}

    # Same event already stored: attach this source, then update or record a conflict.
    _link_source(conn, dup["id"], source["id"], d, meta, now)
    best = _row(conn, "SELECT max(CASE s.kind " + " ".join(f"WHEN '{k}' THEN {v}" for k, v in PRECEDENCE.items()) +
                " END) p FROM event_source es JOIN source s ON s.id = es.source_id WHERE es.event_id = ? AND s.id != ?",
                (dup["id"], source["id"]))["p"] or 0
    mine = PRECEDENCE[source["kind"]]
    diffs = {f: v for f, v in incoming.items()
             if v is not None and not (f == "price_type" and v == "unknown") and str(v) != str(dup[f] if dup[f] is not None else "")}
    result = "duplicate"
    if diffs and mine >= best:
        for f, v in diffs.items():
            _log(conn, dup["id"], f, dup[f], v, now, source["id"], agent)
        sets = ", ".join(f"{f} = ?" for f in diffs)
        conn.execute(f"UPDATE event SET {sets}, updated_at = ? WHERE id = ?", (*diffs.values(), now, dup["id"]))
        result = "updated"
    elif diffs.keys() & CONFLICT_FIELDS:
        note = "; ".join(f"{f}: {dup[f]} vs {v} ({source['name']})" for f, v in diffs.items() if f in CONFLICT_FIELDS)
        merged = f"{dup['conflict_note']}; {note}" if dup["conflict_note"] else note
        conn.execute("UPDATE event SET conflict_note = ?, updated_at = ? WHERE id = ?", (merged, now, dup["id"]))
        _log(conn, dup["id"], "conflict_note", dup["conflict_note"], merged, now, source["id"], agent)
    _bump_stat(conn, source["id"], "accepted")
    recompute_confidence(conn, dup["id"])
    return {"result": result, "reason": None, "event_id": dup["id"], "dropped_tags": dropped_tags}


def _link_source(conn, event_id, source_id, d, meta, now):
    conn.execute(
        "INSERT INTO event_source (event_id, source_id, page_url, evidence_quote, read_at, agent, skill_version, model) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (event_id, source_id) DO UPDATE SET page_url = excluded.page_url, "
        "evidence_quote = excluded.evidence_quote, read_at = excluded.read_at, agent = excluded.agent, "
        "skill_version = excluded.skill_version, model = excluded.model",
        (event_id, source_id, d["page_url"], d["evidence_quote"], now, meta.get("agent"), meta.get("skill_version"), meta.get("model")))
    recompute_confidence(conn, event_id)


# ---------------------------------------------------------------- review (PATCH /events/{id})

def review_event(conn, event_id: str, patch: dict, meta: dict, now: str) -> dict:
    e = _require(_row(conn, "SELECT * FROM event WHERE id = ?", (event_id,)), "event", event_id)
    agent = meta.get("agent")
    if "status" in patch and patch["status"] is not None:
        if patch["status"] not in ("active", "cancelled", "inactive"):
            raise ApiError(422, f"Unknown status '{patch['status']}'", "Use active, cancelled or inactive. Events are never deleted.")
        if patch["status"] != e["status"]:
            _log(conn, event_id, "status", e["status"], patch["status"], now, None, agent)
            conn.execute("UPDATE event SET status = ?, last_verified = CASE WHEN ? = 'active' THEN ? ELSE last_verified END, "
                         "updated_at = ? WHERE id = ?", (patch["status"], patch["status"], now, now, event_id))
    if patch.get("category"):
        if patch["category"] not in CATEGORIES:
            raise ApiError(422, f"Unknown category '{patch['category']}'", "Out-of-scope events should be set to inactive instead.")
        _log(conn, event_id, "category", e["category"], patch["category"], now, None, agent)
        conn.execute("UPDATE event SET category = ?, updated_at = ? WHERE id = ?", (patch["category"], now, event_id))
    if patch.get("conflict_note"):
        _log(conn, event_id, "conflict_note", e["conflict_note"], patch["conflict_note"], now, None, agent)
        conn.execute("UPDATE event SET conflict_note = ?, updated_at = ? WHERE id = ?", (patch["conflict_note"], now, event_id))
    if patch.get("merge_into"):
        target = _require(_row(conn, "SELECT * FROM event WHERE id = ?", (patch["merge_into"],)), "event", patch["merge_into"])
        if target["id"] == event_id:
            raise ApiError(422, "An event cannot be merged into itself", "Pick the other duplicate's id.")
        conn.execute("INSERT OR IGNORE INTO event_source (event_id, source_id, page_url, evidence_quote, read_at, agent, skill_version, model) "
                     "SELECT ?, source_id, page_url, evidence_quote, read_at, agent, skill_version, model FROM event_source WHERE event_id = ?",
                     (target["id"], event_id))
        conn.execute("UPDATE event SET merged_into = ?, status = 'inactive', updated_at = ? WHERE id = ?", (target["id"], now, event_id))
        _log(conn, event_id, "merged_into", None, target["id"], now, None, agent)
        recompute_confidence(conn, target["id"])
    if patch.get("note"):
        _log(conn, event_id, "note", None, patch["note"], now, None, agent)
    recompute_confidence(conn, event_id)
    return {"event": _event_json(conn, _row(conn, "SELECT * FROM event WHERE id = ?", (event_id,)))}


def recheck_event(conn, event_id: str, fetcher: PageFetcher) -> dict:
    """Re-read every page behind an event (fresh, no cache) and confirm its quote is still there.
    The Reviewer uses this instead of reading pages itself: checking quotes is plain code's job."""
    _require(_row(conn, "SELECT 1 FROM event WHERE id = ?", (event_id,)), "event", event_id)
    out = []
    for r in conn.execute("SELECT es.*, s.name, s.kind FROM event_source es JOIN source s ON s.id = es.source_id WHERE es.event_id = ?",
                          (event_id,)).fetchall():
        try:
            page = fetcher.fetch(r["page_url"], fresh=True)
            found, error = quote_on_page(r["evidence_quote"], page.text), None
            context = quote_context(r["evidence_quote"], page.text) if found else None
        except Exception as exc:  # noqa: BLE001
            found, error, context = False, str(exc)[:200], None
        out.append({"source_id": r["source_id"], "source_name": r["name"], "kind": r["kind"], "page_url": r["page_url"],
                    "quote": r["evidence_quote"], "quote_still_on_page": found, "context": context, "error": error})
    return {"event_id": event_id, "all_quotes_found": bool(out) and all(o["quote_still_on_page"] for o in out), "sources": out}


def review_queue(conn, area_id: str | None, status: str) -> list[dict]:
    q, args = "SELECT * FROM event WHERE status = ? AND merged_into IS NULL", [status]
    if area_id:
        q += " AND area_id = ?"
        args.append(area_id)
    return [_event_json(conn, r) for r in conn.execute(q + " ORDER BY start", args)]


# ---------------------------------------------------------------- tailor

def needs_rank(conn, trip_id: str) -> dict:
    trip = _require(_row(conn, "SELECT * FROM trip WHERE id = ?", (trip_id,)), "trip", trip_id)
    rows = conn.execute("SELECT e.* FROM trip_event te JOIN event e ON e.id = te.event_id "
                        "WHERE te.trip_id = ? AND te.status != 'removed'", (trip_id,)).fetchall()
    pending = _row(conn, "SELECT count(*) n FROM trip_event WHERE trip_id = ? AND needs_rank = 1 AND status != 'removed'", (trip_id,))["n"]
    profile = {k: trip[k] for k in ("id", "name", "description", "age_group", "location_name", "date_from", "date_to")}
    # Ranks are relative, so the Tailor sees every matched event whenever at least one needs ranking.
    events = [_event_json(conn, r, trip, "concise") for r in rows] if pending else []
    return {"trip": profile, "needs_rank": pending, "events": events}


def set_rank(conn, trip_id: str, event_id: str, body: dict) -> dict:
    link = _require(_row(conn, "SELECT * FROM trip_event WHERE trip_id = ? AND event_id = ?", (trip_id, event_id)),
                    "trip event", f"{trip_id}/{event_id}")
    reason = (body.get("reason") or "").strip()
    if not reason:
        raise ApiError(422, "reason is required", "Give a one-line reason that names a fact from the trip profile.")
    suitability = body.get("suitability") or "ok"
    if suitability not in ("ok", "poor"):
        raise ApiError(422, "suitability must be ok or poor", "Use 'poor' for clearly unsuitable events; never drop them.")
    conn.execute("UPDATE trip_event SET rank = ?, rank_reason = ?, suitability = ?, needs_rank = 0 WHERE trip_id = ? AND event_id = ?",
                 (int(body["rank"]), reason[:300], suitability, trip_id, event_id))
    return {"trip_id": trip_id, "event_id": link["event_id"], "rank": int(body["rank"])}


def windows(conn, area_id: str) -> dict:
    _require(_row(conn, "SELECT 1 FROM area WHERE id = ?", (area_id,)), "area", area_id)
    today = date.today().isoformat()
    rows = conn.execute("SELECT id, date_from, date_to FROM trip WHERE area_id = ? AND date_to >= ? ORDER BY date_from", (area_id, today))
    return {"windows": [{"from": r["date_from"], "to": r["date_to"], "trip_id": r["id"]} for r in rows]}
