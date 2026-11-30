# API Contract (v1)

One FastAPI server. JSON in and out. Errors are always `{"detail": {"error": "<what went wrong>", "fix": "<how to fix the request>"}}` with a 4xx status, including request-validation errors.
Events also carry `last_verified` (when the Reviewer last activated them).

Dates are ISO `YYYY-MM-DD`; timestamps are ISO 8601 UTC. Times of day (`start_time`) are local SAST `HH:MM`.

**Confidence bands** (for both event confidence and source trust): `80–100 Very likely`, `60–79 Likely`, `40–59 Uncertain`, `0–39 Unlikely`.
**Categories:** `festival | sport | food_wine | arts | nature | fitness`.
**TripEvent status:** `new | seen | changed | removed`.

---

## Planner API (web UI and planning agents)

### `GET /config`
`{"demo": true}`. When `demo` is true, the UI shows the demo pipeline screen.

### `POST /trips` → 201
```json
{"name": "Weber · wine and birding", "organizer": "A. Planner",
 "description": "Retired couple from Germany, late 60s. Love wine and birding. Prefer a relaxed pace.",
 "age_group": "60+", "location_name": "Hermanus, Western Cape",
 "lat": -34.4187, "lng": 19.2345, "radius_km": 50,
 "date_from": "2027-06-20", "date_to": "2027-07-05"}
```
`lat`/`lng` are optional; if they're left out, the server geocodes `location_name`. `radius_km` defaults to 50.
Response: `{"trip": TripSummary, "coverage": "ready" | "pending"}`. `pending` means a new area was created and its sources still need scouting.

### `GET /trips`
`{"trips": [TripSummary]}`

**TripSummary**
```json
{"id": "t_8f2c", "name": "...", "organizer": "...", "description": "...", "age_group": "60+",
 "location_name": "Hermanus, Western Cape", "lat": -34.4187, "lng": 19.2345, "radius_km": 50,
 "date_from": "2027-06-20", "date_to": "2027-07-05", "last_viewed_at": null,
 "area": {"id": "a_hermanus", "name": "Hermanus, Western Cape", "status": "active", "sources": 6, "last_run_at": "2026-11-29T08:00:00Z"},
 "coverage": "ready", "counts": {"events": 4, "new": 2, "changed": 1}}
```

### `PATCH /trips/{id}`
Any `POST /trips` fields. Returns `{"trip": TripSummary, "coverage": ...}`. Changing the location, radius or dates re-runs the coverage check and the matcher.

### `GET /trips/{id}/events`
Query (all optional):
- `status=new,changed` (default: everything except removed rows already marked viewed)
- `min_confidence=60`
- `category=arts`
- `detail=full|concise` (default `full`; `concise` drops `summary`, the source `quote` and `page_url`)

```json
{"trip": TripSummary,
 "events": [{
   "id": "e_19ab", "name": "Hermanus Country Market", "summary": "...", "category": "food_wine",
   "kind": "recurring", "start": "2027-06-20", "end": "2027-07-05", "start_time": "09:00",
   "date_precision": "day", "recurrence": "every Saturday, 09:00 – 14:00",
   "venue": "Hermanus Cricket Club", "town": "Hermanus", "distance_km": 1.2, "location_precision": "venue",
   "price": {"type": "unknown", "min": null, "max": null, "note": null, "booking_url": null},
   "confidence": {"score": 70, "band": "Likely", "explanation": "Best source 90 (organiser: Hermanus Country Market) − 20 because sources disagree."},
   "event_status": "active", "conflict_note": "Opening hours differ: ...",
   "trip": {"rank": 3, "rank_total": 4, "rank_reason": "...", "suitability": "ok", "status": "changed",
            "change": "start_time: 08:00 → 09:00"},
   "sources": [{"id": "s_77", "name": "Hermanus Country Market", "url": "https://hermanuscountrymarket.co.za",
                "page_url": "https://hermanuscountrymarket.co.za", "kind": "organiser",
                "trust": {"score": 90, "band": "Very likely"},
                "quote": "every Saturday from 9am to 2pm", "read_at": "2026-11-29T08:01:00Z",
                "verified_by": "A. Planner", "verified_at": "2026-11-28T10:00:00Z"}]
 }]}
```
Events are sorted by `trip.rank`, with unranked events last, then by `start`.

### `GET /events/{id}?trip={trip_id}`
`{"event": <same object as above, with "trip" filled only when ?trip= is given>, "trip_summary": TripSummary | null, "changes": [{"changed_at": "...", "field": "start_time", "old": "08:00", "new": "09:00", "source_name": "...", "agent": "reviewer"}]}`. In this response each source also carries `"score_breakdown": {"authority": 40, "freshness": 18, "corroboration": 18, "extraction": 14}`.

### `POST /trips/{id}/viewed`
Marks the trip as viewed: `new`/`changed` → `seen`, and `removed` links are cleared. Returns `{"trip_id": "...", "last_viewed_at": "..."}`.

### `POST /sources/{id}/verify` / `DELETE /sources/{id}/verify`
Body for POST: `{"verified_by": "A. Planner"}`. Returns `{"source": {...source object with trust...}}`. Verification raises `trust_score` to at least 80, and event confidence is recomputed.

### `POST /trips/{id}/refresh` → 202 (demo only)
`{"run_id": "r_20261130_201500"}`. Returns 404 unless `ENABLE_DEMO_ENDPOINTS=1`. If a run for the same area is already in progress, its `run_id` is returned.

### `GET /pipeline-runs/{run_id}` (demo only)
```json
{"run_id": "...", "trip_id": "...", "area_id": "...", "status": "running|done|failed",
 "steps": [{"name": "scout|finder|reviewer|matcher|tailor", "status": "pending|running|done|skipped|failed",
            "done": 3, "total": 6, "note": "..."}],
 "counts": {"events_created": 1, "events_updated": 2, "rejected": 1},
 "log": ["finder hermanusfynarts.co.za: 1 created"], "cost_usd": 0.03,
 "started_at": "...", "finished_at": null}
```

---

## Agent API (pipeline agents only)

Agents send the headers `X-Agent`, `X-Skill-Version` and `X-Model`. The server stores them with every write.

| Call | Purpose |
|---|---|
| `GET /areas?status=pending` | Areas to scout |
| `GET /areas/{id}` | One area |
| `GET /areas/{id}/windows` | `{"windows": [{"from": "...", "to": "...", "trip_id": "..."}]}` |
| `PATCH /areas/{id}` | `{"status": "active"}`, used by the scheduler after scouting |
| `GET /sources?area={id}` / `?scope=national` / `GET /sources/{id}` | Sources |
| `POST /sources/{id}/page-check` | `{"page_url"}` (optional) → `{"result": "changed\|unchanged"}`. Lets the Finder skip pages that haven't changed |
| `POST /sources` | Candidate source plus evidence. The server scores it. Returns `{"source": ..., "result": "created|duplicate"}` |
| `POST /events` | One extracted event. Returns `{"result": "created|updated|duplicate|rejected", "reason": "...", "event_id": "...", "dropped_tags": [...]}`. Audience tags not found on the page are dropped |
| `GET /events?status=unverified&area={id}` | Review queue |
| `POST /events/{id}/recheck` | `{"all_quotes_found": bool, "sources": [{"source_id", "page_url", "quote", "quote_still_on_page", "context", "error"}]}`. The server re-reads the pages fresh; `context` is the page text around the quote |
| `PATCH /events/{id}` | `{"status", "merge_into", "category", "conflict_note", "note"}` |
| `POST /areas/{id}/match` | Re-runs the Trip Matcher for every trip in the area |
| `GET /trip-events?needs_rank=1&trip={id}` | `{"trip": {...profile}, "events": [concise events]}` |
| `PUT /trip-events/{trip_id}/{event_id}/rank` | `{"rank": 1, "reason": "...", "suitability": "ok|poor"}` |

`POST /events` body: see `pipeline/.claude/skills/event-extraction/SKILL.md`. Reasons for `rejected`: `quote_not_on_page`, `page_unreachable`, `date_invalid`, `year_out_of_range`, `date_in_past`, `outside_windows`, `out_of_scope`, `source_excluded`, `geocode_failed`.
