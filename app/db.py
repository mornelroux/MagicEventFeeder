"""SQLite storage: the 7 tables from docs/diagrams/event-feed-v5.drawio."""
import sqlite3
import threading
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS area (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  lat REAL NOT NULL,
  lng REAL NOT NULL,
  radius_km REAL NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending', 'active', 'dormant')),
  last_scouted_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trip (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  organizer TEXT,
  description TEXT,
  age_group TEXT,
  location_name TEXT NOT NULL,
  lat REAL NOT NULL,
  lng REAL NOT NULL,
  radius_km REAL NOT NULL,
  date_from TEXT NOT NULL,
  date_to TEXT NOT NULL,
  area_id TEXT REFERENCES area(id),
  last_viewed_at TEXT,
  created_at TEXT NOT NULL,
  CHECK (date_from <= date_to)
);

CREATE TABLE IF NOT EXISTS source (
  id TEXT PRIMARY KEY,
  area_id TEXT REFERENCES area(id),
  scope TEXT NOT NULL DEFAULT 'area' CHECK (scope IN ('area', 'national')),
  name TEXT NOT NULL,
  url TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('organiser', 'official', 'venue', 'ticketing', 'media', 'aggregator')),
  evidence_json TEXT NOT NULL DEFAULT '{}',
  trust_score INTEGER NOT NULL DEFAULT 0,
  score_breakdown_json TEXT NOT NULL DEFAULT '{}',
  excluded INTEGER NOT NULL DEFAULT 0,
  excluded_reason TEXT,
  planner_verified_by TEXT,
  planner_verified_at TEXT,
  last_content_hash TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (url, area_id)
);

CREATE TABLE IF NOT EXISTS event (
  id TEXT PRIMARY KEY,
  area_id TEXT NOT NULL REFERENCES area(id),
  name TEXT NOT NULL,
  summary TEXT,
  category TEXT NOT NULL CHECK (category IN ('festival', 'sport', 'food_wine', 'arts', 'nature', 'fitness')),
  tags_json TEXT NOT NULL DEFAULT '[]',
  kind TEXT NOT NULL CHECK (kind IN ('single', 'recurring', 'run', 'season')),
  start TEXT NOT NULL,
  end TEXT NOT NULL,
  start_time TEXT,
  date_precision TEXT NOT NULL DEFAULT 'day' CHECK (date_precision IN ('day', 'month')),
  recurrence TEXT,
  venue TEXT,
  town TEXT,
  lat REAL,
  lng REAL,
  location_precision TEXT CHECK (location_precision IN ('venue', 'town')),
  price_type TEXT NOT NULL DEFAULT 'unknown' CHECK (price_type IN ('free', 'paid', 'unknown')),
  price_min REAL,
  price_max REAL,
  price_note TEXT,
  booking_url TEXT,
  confidence INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'unverified' CHECK (status IN ('unverified', 'active', 'cancelled', 'inactive')),
  merged_into TEXT REFERENCES event(id),
  conflict_note TEXT,
  last_verified TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  CHECK (start <= end)
);
CREATE INDEX IF NOT EXISTS event_by_area_dates ON event (area_id, start, end);

CREATE TABLE IF NOT EXISTS event_source (
  event_id TEXT NOT NULL REFERENCES event(id),
  source_id TEXT NOT NULL REFERENCES source(id),
  page_url TEXT NOT NULL,
  evidence_quote TEXT NOT NULL,
  read_at TEXT NOT NULL,
  agent TEXT,
  skill_version TEXT,
  model TEXT,
  PRIMARY KEY (event_id, source_id)
);

CREATE TABLE IF NOT EXISTS event_change (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL REFERENCES event(id),
  changed_at TEXT NOT NULL,
  field TEXT NOT NULL,
  old TEXT,
  new TEXT,
  source_id TEXT,
  agent TEXT
);
CREATE INDEX IF NOT EXISTS event_change_by_event ON event_change (event_id, changed_at);

CREATE TABLE IF NOT EXISTS trip_event (
  trip_id TEXT NOT NULL REFERENCES trip(id) ON DELETE CASCADE,
  event_id TEXT NOT NULL REFERENCES event(id),
  rank INTEGER,
  rank_reason TEXT,
  suitability TEXT CHECK (suitability IN ('ok', 'poor')),
  status TEXT NOT NULL CHECK (status IN ('new', 'seen', 'changed', 'removed')),
  needs_rank INTEGER NOT NULL DEFAULT 1,
  first_matched_at TEXT NOT NULL,
  last_matched_at TEXT NOT NULL,
  PRIMARY KEY (trip_id, event_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS trip_event_by_event ON trip_event (event_id, trip_id);
"""

_lock = threading.Lock()


def connect(path: str) -> sqlite3.Connection:
    """Open a connection with the schema applied. One shared connection per process is enough at this scale."""
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)  # autocommit
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL") if path != ":memory:" else None
    conn.executescript(SCHEMA)
    return conn


def lock() -> threading.Lock:
    """Serialises multi-statement writes from API threads."""
    return _lock


def now_iso() -> str:
    # Microseconds matter: the matcher compares change times with match times, and a pipeline can
    # log a change and re-match within the same second.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
