# Agent Pipeline Spec

Status: draft, 30 Nov 2026. Model: `diagrams/event-feed-v5.drawio`.
Items marked **[default — confirm]** are my proposals, not your decisions yet.

---

## 1. Shape

Four runtime agents, each a normal Claude with **one skill**, the shared **`event-feed-api`** skill, and a short allowed-tools list. Agents reach data **only through the Agent API**. Plain server code does everything that must be exact: date checks, deduplication, scores, coordinates, matching.

```
CreateTrip ─► Coverage check ─► (new Area) ─► Source Scout ─► Event Finder ×N ─► Event Reviewer ─► Trip Matcher (SQL) ─► Trip Tailor
Weekly     ─► active Areas only ──────────────────────────────► Event Finder ×N ─► Event Reviewer ─► Trip Matcher (SQL) ─► Trip Tailor
```

**Runtime:** a Python scheduler starts one headless Claude Code job per unit of work (`claude -p` with the agent's prompt, from the `pipeline/` folder, so its `.claude/skills/` load). Jobs run in parallel with a concurrency limit. **[default — confirm]** Measure Claude Code's per-call overhead in the first end-to-end test. If it dominates the Finder's cost, move the Finder to the Agent SDK or plain Claude API calls with the same skill text.

## 2. Scope: what counts as an event (confirmed)

| In scope | Out of scope |
|---|---|
| Festivals | Church events (services, bazaars, fêtes) |
| Sport (matches, races, tournaments) | Civic / municipal events: council meetings, public participation, voting days, municipal notices |
| Food & wine (markets, tastings, wine festivals) | Informal events: pub quizzes, open-mic nights, weekly specials |
| Arts (music, theatre, exhibitions, art routes) | |
| Nature seasons (whales, flowers, migration, birding) | |
| Fitness / exercise (parkrun, fun runs, trail runs, cycle races, walks) | |

Rules for the edge cases:
- **Judge by what the event is, not where it is held.** A FynArts concert in a church hall is in. A church bazaar is out.
- **A municipality as a source is fine.** The Overstrand events PDF lists festivals and is a high-trust source. Events *organised as civic business* are what's out.
- If an event's category is unclear, the Finder submits it with a note and the Reviewer decides.

## 3. Price (confirmed: on every event)

| Field | Values | Rule |
|---|---|---|
| `price_type` | `free` \| `paid` \| `unknown` | `unknown` unless the source states it. **Never infer it** ("markets are usually free" doesn't count) |
| `price_min`, `price_max` | number, ZAR | Only from stated prices. A single price fills both |
| `price_note` | text | Source wording, e.g. "R150 adults, under-12s free" |
| `booking_url` | url | Ticket or booking page if the source gives one |

Price is shown to planners and given to the Tailor as information. **It is never a reason to rank an event lower**: the travellers are luxury clients.

## 4. Agents

### Source Scout (skill: `source-trust`)

| | |
|---|---|
| Goal | For a pending Area, find sources that list in-scope events, and record trust evidence for each |
| Trigger | A new pending Area. Later, re-scouting stale areas |
| Reads | `GET /areas?status=pending`, `GET /sources?scope=national` |
| Writes | `POST /sources` (with evidence). The server calculates `trust_score` |
| Tools | Web search, web fetch, Agent API |
| Model / budget | Sonnet, max 15 searches and 30 turns per area **[default — confirm]** |
| Never | Put traveller names or preferences in searches (location + dates only). Score sources itself. Use a site whose robots.txt or terms forbid it (submit it as `excluded` with the reason) |
| Done when | 3–10 sources submitted, or every search avenue in the skill is exhausted, with a note |

### Event Finder (skill: `event-extraction`)

| | |
|---|---|
| Goal | Extract in-scope events from one source for one Area's trip date windows |
| Trigger | After scouting a new Area, then weekly for active Areas. One job per (area, source) |
| Reads | `GET /areas/{id}/windows`, `GET /sources/{id}` |
| Writes | `POST /events` with a verbatim `evidence_quote` and price fields |
| Tools | Web fetch, Agent API |
| Model / budget | Haiku, max 10 turns per job **[default — confirm]** |
| Never | Invent or "complete" a date, year, price or recurrence. Produce coordinates (send venue text). Submit events outside the windows or out of scope |
| Done when | Every in-window, in-scope event on the source has been posted, or the page is unchanged (server returns `unchanged`) |

### Event Reviewer (skill: `event-review`)

| | |
|---|---|
| Goal | Turn unverified events into active, cancelled or inactive ones, and resolve duplicates and conflicts |
| Trigger | After the Finder jobs for an Area finish |
| Reads | `GET /events?status=unverified&area={id}`, the event's source pages |
| Writes | `PATCH /events/{id}` (status, merge into another event, category fix, note) |
| Tools | Web fetch, Agent API |
| Model / budget | Sonnet, max 20 turns per area **[default — confirm]** |
| Never | Delete. Pick silently between conflicting sources (record the conflict, so confidence drops). Change dates without evidence |
| Done when | No unverified events are left for the Area |

### Trip Tailor (skill: `trip-ranking`)

| | |
|---|---|
| Goal | Rank a trip's matched events for that traveller, each with a one-line reason |
| Trigger | After the Matcher, only for trips with new or changed TripEvents |
| Reads | `GET /trip-events?needs_rank&trip={id}` (trip profile + concise events) |
| Writes | `PUT /trip-events/{trip_id}/{event_id}/rank` (rank, reason, optional `suitability: poor` flag) |
| Tools | Agent API only. No web access |
| Model / budget | Haiku, upgrade to Sonnet if the reasons are weak in testing. One call per trip **[default — confirm]** |
| Never | Drop events (rank everything). Use price as a penalty. Rely on stereotypes beyond what the trip states. Invent facts about an event |
| Done when | Every TripEvent that needed a rank has one |

## 5. Defaults to confirm

| Item | Default |
|---|---|
| Trip radius | 50 km |
| New Area | Centred on the trip, radius = trip radius + 25 km, so nearby trips reuse it |
| Trust weights | Authority 40 · Freshness 20 · Corroboration 25 · Extraction 15 |
| Confidence bands | 80+ Very likely · 60–79 Likely · 40–59 Uncertain · <40 Unlikely |
| Weekly cost ceiling | **$5/week**. The scheduler stops and reports if a run's token spend would exceed it |
| Stack | Python 3.12, FastAPI, SQLite, headless Claude Code, Nominatim geocoding (cached) |

## 6. Personas (confirmed) and Tailor test cases

| ID | Persona | Trip profile given to the Tailor |
|---|---|---|
| P1 | Retired German couple | "Retired couple from Germany, late 60s. Love wine and birding. Prefer a relaxed pace." age_group: 60+ |
| P2 | Young American family | "Family from the USA with two children under 5." age_group: family, young children |
| P3 | Adventurous newlyweds | "Recently married couple, late 20s, adventurous, active." age_group: 25–30 |

**Test trips** use real events from `research/03-hermanus-sources.md`. Trip A's events are confirmed only in the municipal sheet; re-check them before use.

- **Trip A: Hermanus, 50 km, 1–10 Dec 2026.** Matches: Hermanus Country Market (Sat 5 Dec), parkrun (Sat 5 Dec), Hawston Sea Festival (5 Dec), Stanford 100 Miler (5 Dec), Gansbaai Christmas Lights (Dec, month precision). **Not matched: whale season** (June–November ends before 1 Dec). That's a Matcher test.
- **Trip B: Hermanus, 50 km, 20 Jun – 5 Jul 2027.** Matches: FynArts (24 Jun – 4 Jul 2027), whale season, Country Market (Saturdays), parkrun (Saturdays).

LLM rankings vary from run to run, so the tests check **relative order and flags**, not exact positions:

| Case | Expected |
|---|---|
| P1 · Trip B | FynArts ranks above parkrun. Whale season is in the top 2 |
| P1 · Trip A | Country Market ranks above Stanford 100 Miler |
| P2 · Trip A | Christmas Lights and Country Market both rank above Stanford 100 Miler. The 100 Miler is flagged `suitability: poor` |
| P2 · Trip B | Whale season ranks above FynArts |
| P3 · Trip A | parkrun ranks above Gansbaai Christmas Lights |
| P3 · Trip B | Whale season ranks above Country Market |
| All | Every matched event gets a rank and a non-empty reason that mentions something in the trip profile |

## 7. Checks per agent (how we know it works)

| Agent | Check | Pass bar **[default — confirm]** |
|---|---|---|
| Scout | Run on Hermanus. Compare with the 18 sources in research/03 | Finds the organiser and municipal sources. Excludes Kalfiefees (robots.txt) |
| Finder | Golden set (your 15–25 hand-checked events) | ≥ 90% recall on in-window events. **Zero** invented dates (every quote is found on its page) |
| Reviewer | Planted duplicates and conflicts (Kalfiefees 5–10 vs 1–10 Aug) | Duplicates merged. The conflict is recorded, not silently resolved |
| Tailor | Section 6 cases | All relative-order assertions pass in 3 runs out of 3 |
| Whole pipeline | Hand-worked cases in `01-trip-event-example.md` | Same matches as worked by hand |

Every write records `agent`, `skill_version` and `model`. After changing a skill, re-run its check and compare the results with the previous run.

## 8. Inputs still needed from you

1. Golden set: choose and hand-check 15–25 events from research/03.
2. Confirm or change the defaults in §5 and the per-agent budgets.
3. Your pen-and-paper notes (photo).

## 9. Planner controls: demo trigger and source verification (confirmed)

### RefreshTrip / GetPipelineRun (demo only)
These let a presenter start the pipeline from the web UI and watch it run.

- `POST /trips/{id}/refresh` → `{"run_id": "r_20261130_1"}`. Runs the pipeline for the trip's Area, restricted to that trip's dates: Scout (only if the Area has no sources yet) → Finders → Reviewer → Matcher → Tailor.
- `GET /pipeline-runs/{run_id}`: the UI polls this every 2 s. The scheduler writes progress to `runs/<run_id>.json`, which the server reads. That needs no extra table, because it's the same run log the weekly job writes.

```json
{"run_id":"r_20261130_1","trip_id":"T2","area_id":"hermanus","status":"running",
 "steps":[{"name":"scout","status":"skipped","note":"area already has 6 sources"},
          {"name":"finder","status":"running","done":3,"total":6},
          {"name":"reviewer","status":"pending"},{"name":"matcher","status":"pending"},
          {"name":"tailor","status":"pending"}],
 "counts":{"events_new":2,"events_changed":1,"rejected":1},
 "log":["finder src_fynarts: 1 created, 0 rejected", "..."],"cost_usd":0.03}
```
- Only available when `ENABLE_DEMO_ENDPOINTS=1`. In production, the weekly trigger and CreateTrip start runs.
- One run per Area at a time. A second request returns the run that is already in progress.

### VerifySource / UnverifySource
A planner who knows a source can vouch for it from the event card.

- `POST /sources/{id}/verify` with `{"verified_by": "<planner name>"}`. `DELETE /sources/{id}/verify` removes it.
- Stores `planner_verified_by` and `planner_verified_at` on Source. The UI shows a **"Verified by <name>"** badge on that source wherever it appears.
- Effect on scores: the source's `trust_score` is raised to **at least 80** (Very likely), so events backed by it move up too. A conflict with another source is still recorded and still lowers that event's confidence. The badge vouches for the site, not for every event on it. **[default — confirm]**
- No user accounts in v1, so `verified_by` is a name the UI sends. With authentication, it becomes the logged-in user.
