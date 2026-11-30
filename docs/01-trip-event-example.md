# Worked example: two trips, overlapping radii, shared events

This shows how one event can belong to many trips, and how each trip's event list is built and kept up to date. It uses real Hermanus-area events from `research/03-hermanus-sources.md`. The 2027 dates are **projected** from the 2026 editions; distances are rough straight-line figures.

---

## 1. The idea in one sentence

**Events are stored once, per place. Trips are stored once. A junction table `trip_event` links them, one row per (trip, event) pair.** A shared event is one `event` row with two `trip_event` rows pointing at it.

```
trip  1 ──<  trip_event  >── 1  event
       (one trip has many links;  one event has many links)
```

---

## 2. Schema (SQLite)

```sql
CREATE TABLE event (
  id        TEXT PRIMARY KEY,
  title     TEXT NOT NULL,
  kind      TEXT NOT NULL CHECK (kind IN ('single','recurring','run','season')),
  lat       REAL NOT NULL,
  lng       REAL NOT NULL
);

CREATE TABLE occurrence (
  id        TEXT PRIMARY KEY,
  event_id  TEXT NOT NULL REFERENCES event(id),
  start     DATE NOT NULL,
  end       DATE NOT NULL,
  status    TEXT NOT NULL CHECK (status IN ('scheduled','projected','postponed','rescheduled','cancelled'))
);
CREATE INDEX occ_by_date ON occurrence(start, end);

CREATE TABLE trip (
  id        TEXT PRIMARY KEY,
  base      TEXT NOT NULL,
  lat       REAL NOT NULL,
  lng       REAL NOT NULL,
  radius_km REAL NOT NULL,
  date_from DATE NOT NULL,
  date_to   DATE NOT NULL
);

-- The junction table: the "dynamic list" of events per trip
CREATE TABLE trip_event (
  trip_id          TEXT NOT NULL REFERENCES trip(id),
  event_id         TEXT NOT NULL REFERENCES event(id),
  first_matched_at TIMESTAMP NOT NULL,
  last_matched_at  TIMESTAMP NOT NULL,
  match_state      TEXT NOT NULL CHECK (match_state IN ('new','seen','changed','removed')),
  planner_status   TEXT NOT NULL DEFAULT 'none'
                   CHECK (planner_status IN ('none','shortlisted','dismissed')),
  PRIMARY KEY (trip_id, event_id)          -- a pair can only be linked once
);
```

The composite primary key `(trip_id, event_id)` enforces "each event at most once per trip" and makes "events for trip X" a fast index lookup.

---

## 3. The data

### Events (stored once, collected by the weekly pipeline, with no knowledge of trips)

| id | title | kind | location | ≈ km from Hermanus | ≈ km from Stanford |
|---|---|---|---|---|---|
| E1 | Hermanus Country Market | recurring (every Sat) | Hermanus Cricket Club | 0 | 21 |
| E2 | Southern right whale season | season (Jun–Nov) | Walker Bay, Hermanus | 0 | 21 |
| E3 | Fernkloof Flower Show | recurring (annual) | Fernkloof, Hermanus | 4 | 18 |
| E4 | Stanford in Bloom | recurring (annual) | Stanford | 21 | 0 |
| E5 | Stanford Wine & Cheese Festival | recurring (annual) | Stanford | 21 | 0 |
| E6 | Hermanus Whale Festival | recurring (annual) | Hermanus | 0 | 21 |

### Occurrences relevant to Sep–Oct 2027

| event | start | end | status | why |
|---|---|---|---|---|
| E1 | 2027-09-18 | 2027-09-18 | scheduled | weekly rule (Saturdays) |
| E1 | 2027-09-25 | 2027-09-25 | scheduled | weekly rule |
| E1 | 2027-10-02 | 2027-10-02 | scheduled | weekly rule |
| E2 | 2027-06-01 | 2027-11-30 | scheduled | season, month precision |
| E3 | 2027-09-24 | 2027-09-26 | projected | 2026 was 25–27 Sep (last weekend of Sept) |
| E4 | 2027-09-11 | 2027-09-26 | projected | 2026 was 12–27 Sep |
| E5 | 2027-10-02 | 2027-10-02 | projected | 2026 was Sat 3 Oct |
| E6 | 2027-10-01 | 2027-10-03 | projected | 2026 was Fri–Sun 2–4 Oct |

### Trips

| id | base | radius | dates |
|---|---|---|---|
| T1 | Hermanus | 10 km | 2027-09-18 → 2027-09-24 |
| T2 | Stanford | 25 km | 2027-10-01 → 2027-10-07 |

The circles overlap: Hermanus is ~21 km from Stanford, which is inside T2's 25 km radius.

---

## 4. Matching: how a trip's list is built

An event matches a trip when **both** of these are true:
1. **Place:** distance(event, trip base) ≤ radius
2. **Time:** at least one occurrence overlaps the trip: `start <= date_to AND end >= date_from`

```sql
-- distance_km() is a small haversine function registered from Python
SELECT DISTINCT e.id
FROM event e
JOIN occurrence o ON o.event_id = e.id
WHERE distance_km(e.lat, e.lng, :lat, :lng) <= :radius_km
  AND o.start <= :date_to
  AND o.end   >= :date_from
  AND o.status != 'cancelled';
```

### Worked by hand

| event | T1 place (≤10 km from Hermanus) | T1 time (18–24 Sep) | **T1?** | T2 place (≤25 km from Stanford) | T2 time (1–7 Oct) | **T2?** |
|---|---|---|---|---|---|---|
| E1 Country Market | 0 ✓ | Sat 18 Sep ✓ | **yes** | 21 ✓ | Sat 2 Oct ✓ | **yes** |
| E2 Whale season | 0 ✓ | Jun–Nov ✓ | **yes** | 21 ✓ | Jun–Nov ✓ | **yes** |
| E3 Fernkloof Flower Show | 4 ✓ | 24–26 Sep ✓ (overlaps 24th) | **yes** | 18 ✓ | ends 26 Sep ✗ | no |
| E4 Stanford in Bloom | 21 ✗ | — | no | 0 ✓ | ends 26 Sep ✗ | no |
| E5 Wine & Cheese | 21 ✗ | — | no | 0 ✓ | 2 Oct ✓ | **yes** |
| E6 Whale Festival | 0 ✓ | 1–3 Oct ✗ | no | 21 ✓ | 1–3 Oct ✓ | **yes** |

Each filter rules out events on its own: E4 fails **place** for T1 and **time** for T2, so it matches neither trip. That makes it a useful test case.

### Resulting junction rows (first run, 2027-01-15)

| trip_id | event_id | match_state | planner_status |
|---|---|---|---|
| T1 | E1 | new | none |
| T1 | E2 | new | none |
| T1 | E3 | new | none |
| T2 | **E1** | new | none |
| T2 | **E2** | new | none |
| T2 | E5 | new | none |
| T2 | E6 | new | none |

- **T1 has 3 events, T2 has 4, and E1 and E2 are shared.** Each shared event is stored once in `event` and appears in two `trip_event` rows.
- Nothing about the overlap needed special handling. Both trips ran the same query against the same event table.

```sql
SELECT count(*) FROM trip_event WHERE trip_id = 'T1' AND match_state != 'removed';  -- 3
SELECT trip_id   FROM trip_event WHERE event_id = 'E1';                             -- T1, T2
```

**Same event, different occurrences:** E1 is linked to both trips, but T1 cares about Sat 18 Sep and T2 about Sat 2 Oct. The link is per *event*; which dates apply is worked out by filtering occurrences to the trip window when the list is displayed.

---

## 5. Planner state lives on the link

Two planners work on the two trips:

```sql
UPDATE trip_event SET planner_status = 'shortlisted' WHERE trip_id = 'T1' AND event_id = 'E1';
UPDATE trip_event SET planner_status = 'dismissed'   WHERE trip_id = 'T2' AND event_id = 'E1';
```

| trip_id | event_id | planner_status |
|---|---|---|
| T1 | E1 | **shortlisted** |
| T2 | E1 | **dismissed** |

The same market is wanted for one traveller and not for the other. This status can't be stored on `event`, which is shared, or on `trip`, which has many events. It belongs to the **pair**, which is why the junction table holds more than two IDs.

---

## 6. Revisit months later: "what changed?"

Between January and May 2027 the weekly pipeline records two changes:
1. **E6 Whale Festival** publishes its 2027 dates: 1–3 Oct, status `projected → scheduled`.
2. **E5 Wine & Cheese** announces Sat **9 Oct** 2027. That's after T2 ends on 7 Oct.

On 2027-05-10 T2's planner opens the trip. The system re-runs the match query and compares the result with the stored rows:

| event | in stored rows? | in new result? | event changed since last_matched_at? | → match_state |
|---|---|---|---|---|
| E1 | yes | yes | no | seen |
| E2 | yes | yes | no | seen |
| E5 | yes | **no** | yes (date moved) | **removed** |
| E6 | yes | yes | yes (status confirmed) | **changed** |

What the planner sees:

> **Since you last looked (15 Jan):**
> - ✅ Hermanus Whale Festival is confirmed for 1–3 Oct 2027 (was projected)
> - ⚠️ Stanford Wine & Cheese moved to 9 Oct, which is outside your trip dates

The "changed" check reads the `event_change` log (see the design doc §3) for entries on that event after `last_matched_at`. The "removed" row is kept, not deleted, so the planner gets told about it instead of the event quietly disappearing.

The comparison is a set difference, done in Python or SQL:
- `new_ids − stored_ids` → new matches
- `stored_ids − new_ids` → removed
- `stored ∩ new` with a change-log entry → changed

---

## 7. Cost (Big-O)

- Matching one trip: an index range scan on occurrence dates, then a distance check on the candidates. Roughly O(log n + k), where n is the number of occurrences and k the number in the date window. At hundreds to thousands of events per place this takes milliseconds.
- Comparing on revisit: O(m), where m is the number of events linked to the trip (usually under 50).
- Storage: one `trip_event` row per (trip, event) match. Events are never copied per trip, so 1,000 trips sharing the whale season still means **one** whale-season row.
- An exact spatial index (e.g. SQLite R*Tree) isn't needed at this scale. Add it only if events per region reach hundreds of thousands.

---

## 8. Terminology

| Term | Meaning here |
|---|---|
| **Many-to-many relationship** | One trip has many events; one event belongs to many trips |
| **Junction table** (also *join / association / bridge / link table*) | `trip_event`: one row per (trip, event) pair |
| **Composite primary key** | `(trip_id, event_id)`: stops duplicate links |
| **Attributes on the relationship** | `planner_status`, `match_state`: facts about the pair, not about either side |
| **Materialised result / snapshot** | Storing the match result so later runs can be compared against it |
