# Event Feed: Preliminary Design Review

> **Decision update 3 (30 Nov 2026).** The current model is `diagrams/event-feed-v5.drawio`. Agent details are in `02-agent-pipeline-spec.md`.
> 6. **Scope.** In: festivals, sport, food & wine, arts, nature seasons, fitness/exercise (including parkrun). Out: church events, civic/municipal business (council meetings, voting days), and informal events (pub quizzes). Each event is judged by what it is, not by its venue.
> 7. **Price on every event.** `free | paid | unknown`, plus a ZAR range, a note and a booking link, all taken only from the source.
> 8. **Planner API sits inside the server.** `GetTripEvents` returns one joined response (details, price, confidence, rank and reason, flags, and sources with links and quotes). `MarkTripViewed` moves `last_viewed_at`.
> 9. **Personas for Tailor tests:** a retired German couple (wine, birding), a young American family (two children under 5), and adventurous newlyweds (late 20s).
> 10. **Demo trigger:** `RefreshTrip` + `GetPipelineRun` (demo only) start the pipeline from the UI and report its progress from the run log file.
> 11. **Planner source verification:** `VerifySource` / `UnverifySource` add a "Verified by" badge and raise the source's trust score to at least 80.
>
> **Decision update 2 (30 Nov 2026), trip-driven. This supersedes update 1 where they conflict.** The model at that point was `diagrams/event-feed-v4.drawio`.
> 3. **Trips drive coverage; Southern Africa scale.** A trip has one location (no multi-stop). On CreateTrip, an active **Area** that already covers the trip's circle is reused. Otherwise a new Area starts the **Source Scout** agent. Weekly collection runs only for areas with upcoming trips; an area goes dormant when its last trip ends. Cost scales with active areas, not trips.
> 4. **Store only events that match a trip.** An event is kept only if it is inside at least one trip's radius **and** overlaps that trip's dates. Gaps between trips in the same area are not stored. The Finder searches only within the area's trip date windows. *What we accept:* a new trip, or new dates, in an existing area needs a targeted collection for the new window, so its results aren't instant.
> 5. **Sources are ranked, not approved.** Every permitted source is used. Code computes `trust_score` (0–100) from authority, freshness, corroboration and extraction quality. Event confidence is the best source score, −20 if sources conflict, otherwise +10 if a second independent source agrees. It is shown in bands: Very likely / Likely / Uncertain / Unlikely. Only robots.txt or terms exclude a source.
>
> **Decision update 1 (30 Nov 2026).** The model at that point was `diagrams/event-feed-v3.drawio`.
> 1. **Only verified, published events.** No projection, no `expected`/`projected` status, no Projector (this settles OD2 as *no*). A recurrence counts only when the source itself states it (e.g. "every Saturday"); we never infer one from past years. *What we accept:* far-future trips will look sparse until organisers publish dates, and those events then show up as `new` on the trip.
> 2. **Simplicity first.** Six tables: Trip, TripEvent, Event, Source, EventSource, EventChange. Dropped: Occurrence (start/end/recurrence live on Event), Observation (merged into EventSource as evidence), Run (a log file), Coverage areas (the Source list *is* the coverage), and the extra planner endpoints (`GetTripEvents` carries new/changed/removed flags).

Status: **draft for discussion** (30 Nov 2026). This is a starting point for you to challenge, not the design. The pen-and-paper pass and the final calls should be yours. The brief says they test whether you can explain the decisions "without asking the AI".

---

## 1. What the problem actually is

The brief says "build an event feed", but the real job is this:

> **A planner asks: "My traveller is in Hermanus from X to Y. What's on that this person would care about, and how sure are we?"** They ask it 6 to 18 months ahead, then again months later.

Read that way, three things decide the design. Each one is easy to miss if you treat this as a scraping task:

| Hidden requirement | Why it matters | Design consequence |
|---|---|---|
| **Time uncertainty.** Trips are booked 6–18 months out, so most events for that window are *not announced yet*. | A feed of only confirmed events is nearly empty for the trip window when the planner first looks. | Model the *status* (confirmed / expected / cancelled) and the *precision* of dates ("June 2027", "Sat 12 Jun 2027 19:00"). Recurring and annual events can be projected forward. |
| **Repeat visits months apart.** | The planner wants to see *what changed* since last time, not re-read everything. | Keep history. Expose a "changes since <date>" query. |
| **Travellers differ widely.** | What counts as relevant depends on the person. | Store descriptive facts (category, audience, significance). **Rank at read time**, not in the stored data. |

## 1b. System shape: collect on a schedule, answer from the store

Your first sketch had each API request start the search pipeline. This version separates the two: **collection runs on a schedule, and queries read from the store.** A refresh on demand happens only for a place we've never covered or for data that has gone stale.

```
 COLLECT (scheduled, weekly per place)               ANSWER (on request, ms)
 Sources → per-source ingest agents → verify  ──►  Store  ◄── Agent / web UI
   → POST /observations → server merge          (events,      GET /events?from&to
   → change log                                  history,     GET /changes?since
                                                 watches)     POST /watches
       ▲ on-demand refresh only for an uncovered place or stale data
```

Why: cost scales with the number of sources, not the number of queries. Answers are fast and the same for every planner who asks. "What changed" needs a stored baseline. And trips planned 6–18 months ahead need the data to exist before anyone asks. Saved **trip watches** (place, dates, traveller profile) give each planner revisit a "since" point.

## 2. What counts as an event: a taxonomy by *time shape*

All four examples in the brief are "things a traveller could go to". What makes them different is **how their time is described**. That is the core modelling problem:

| Kind | Brief's example | Time representation |
|---|---|---|
| `single` | J. Cole, 12 Dec 2026 | one start (+ optional end) |
| `recurring` | Hermanus Country Market, Saturdays | a rule (RFC 5545 RRULE, e.g. `FREQ=WEEKLY;BYDAY=SA`) + exceptions |
| `run` | Theatre show with 81 dates; year-long exhibition | a date range, + an optional explicit list of performance dates |
| `season` | Southern right whales, June–November | month range, no year, repeats every year, fuzzy edges |

Status sits across all four kinds: **FynArts June 2027** is a `single`/`run` event whose status may be `expected` and whose precision may be `month`.

Two things are deliberately **not** events:
- Permanent attractions (a restaurant, a hiking trail). These have no time element. Flag as out of scope.
- Context such as school holidays and public holidays. These are useful *alongside* the feed (crowds, prices) but are not things to attend. Candidate for later.

The brief's J. Cole (Johannesburg) and Lions v Munster (Ellis Park) examples are ~1,400 km from Hermanus. Read them as a signal that **the model must be place-general**, with Hermanus as the first place, *not* that they belong in a Hermanus feed. They make good negative test cases.

## 3. Data model (first cut)

Three ideas kept separate: **what** the event is, **when** it happens, and **who said so**.

```
Source        id, name, url, kind (tourism board | ticketing | venue | organiser), trust, active
   │
Observation   id, source_id, fetched_at, url, raw_excerpt, extracted_json, extractor_version, content_hash
   │  (what a source said at a point in time: immutable, gives provenance and an audit trail)
   ▼
Event         id, title, summary, category, tags[], audience[], significance (1–3),
              venue, lat, lng, place ("hermanus"),
              kind (single|recurring|run|season), rule (RRULE, for recurring),
              season_months (from,to; for season), booking_url, price_band,
              state (active|deleted), deleted_reason, duplicate_of_id,
              first_seen, last_verified
   │
Occurrence    id, event_id, start, end, date_precision (exact|day|month|season),
              edtf ("2027-06", "2027-06~"), status (scheduled|projected|postponed|
              rescheduled|cancelled), previous_start, projected_from (prior years)
   │  (one row per dated instance, generated for a 24-month horizon; mirrors PredictHQ)
EventChange   event_id, occurrence_id?, changed_at, field, old, new, observation_id
EventSource   event_id ↔ observation_id, per-field provenance   (many sources back one event)
Watch         id, place, trip_from, trip_to, profile, last_seen_at   (planner revisits)
```

*Updated after research (§14):* the time model is now a parent **Event** plus **Occurrence** rows, statuses follow schema.org's `EventStatusType`, and deletes are soft.

Key choices:
- **`earliest_start` / `latest_end` are computed from `time_spec` on every write.** All kinds can then be queried with one interval-overlap query (`earliest_start <= trip_end AND latest_end >= trip_start`). After that, kind-specific code expands recurring rules and seasons into the trip window.
- **No fact without an Observation.** Every event field traces back to a source excerpt. This is the main guard against hallucinated events.
- **Projected events** (e.g. FynArts 2027 inferred from 2025/2026) are stored with `status=expected`, flagged as projected, and linked to the observations they were inferred from.

## 4. API: agent-friendly

"Agent-friendly" means: a few coarse, well-described operations; compact JSON that includes the *why* (status, precision, sources); idempotent writes; clear errors an agent can act on. OpenAPI generated from code means any Claude/Codex can find the API via a spec or `curl`.

**Read (planner-facing)**
- `GET /events?place=hermanus&from=2027-09-10&to=2027-09-17&category=&audience=&include_expected=true`
  Returns events that overlap the window, with recurring/season events expanded to their occurrences inside the window.
- `GET /events/{id}`: full record, with sources and change history.
- `GET /changes?place=hermanus&since=2027-01-15`: what was added, confirmed, moved or cancelled since then.

**Write (ingestion-agent-facing)**
- `POST /observations`: the agent submits what it extracted from a source page (fields + source URL + verbatim excerpt). **The server** decides create / update / possible duplicate, and returns that decision with the matched event. Agents never edit events directly.
- `GET /sources`, `POST /sources/{id}/runs`: what to crawl next, and recording a run.
- `GET /review`: low-confidence or possible-duplicate items for an agent or human to resolve.

**Possibly a thin MCP wrapper** over the same endpoints. Open question 5.

## 5. What the agents do

| Agent | Job | Model tier |
|---|---|---|
| **Ingestor** (one run per source, run in parallel) | Fetch page → extract events into the schema with verbatim evidence → `POST /observations` | Small/cheap (Haiku-class): structured extraction |
| **Reviewer** | Work through `/review`: resolve possible duplicates and ambiguous dates, set significance | Mid-tier, low volume |
| **Planner demo** | Given a traveller profile + dates, call the read API and produce a short, ranked "what's on" note | Any; this is the consumer test |

Deterministic code (not LLMs) owns: date maths, RRULE expansion, interval queries, dedupe blocking keys, change logging. **LLMs at the edges, plain code at the core.**

## 6. Sources for Hermanus (researched; full detail in research/03)

v1 set, ranked by trust (organiser > municipal > ticketing > aggregator):
1. **Overstrand "Cape Whale Coast Events 2026" PDF**: ~40 annual events, plus recurring items. Best single seed source. The year appears only in the document header, so the year has to be inferred.
2. **whalecoast.info weekly/monthly PDFs**, which can be listed through the WordPress media API. The weekly diary is a PNG image, so it's deferred.
3. **Organiser sites**: FynArts, Whale Festival, Country Market, Lighthouse2Lighthouse, Hangklip Marathon.
4. **Quicket**: the only source with schema.org Event JSON-LD, so it can be parsed **without an LLM**. Times are in UTC; convert to SAST.

Excluded: **Kalfiefees' site** (its robots.txt blocks ClaudeBot/GPTBot, so we honour it and use the municipal sheet or manual entry instead), **Facebook** (needs a login, and its terms forbid scraping), and low-trust aggregators (stale data, 404s).

## 7. Relevance and filtering

Two stages, deliberately split:
1. **Ingest filter (loose, deterministic + light LLM):** inside the geo radius, public, attendable, has some time info. Drop church fêtes and private functions only if they are clearly irrelevant. When in doubt, keep and mark `significance=1`.
2. **Read-time ranking (strict, per traveller):** time overlap → distance → significance → match to traveller interests/audience. The consuming agent does the personal matching using `category`, `audience` and `tags`.

The underlying rule: *don't throw away data at ingest because of one traveller's taste.*

## 8. Principles (rule → what we accept)

1. **No source, no event.** Every fact links to a source excerpt. *Accept:* we miss events that exist only in people's heads, and ingestion is a little slower.
2. **Say how sure we are.** Status and date precision are always explicit; never invent a specific date. *Accept:* a richer time model, and consumers must handle "June 2027, TBC".
3. **Store facts, rank at read time.** No traveller personalisation in the stored data. *Accept:* the consuming agent does more work per query.
4. **LLMs at the edges, plain code at the core.** *Accept:* more schema up front; less "just ask the model".
5. **Boring stack (Python, FastAPI, SQLite).** *Accept:* single-node only. Horizontal scale is "a problem we don't have yet" (their handbook's own phrase about Rust).

## 9. Open decisions (the few that change the design)

**OD1. Geographic scope.** Hermanus town, Overberg within ~1 h drive, or including Cape Town (~1.5 h)?
*Recommend:* store lat/lng for everything and query by radius, default 60 km. Cape Town is opt-in.
*Worked example:* a Cape Town Philharmonic concert. Under "town only" it never appears. Under "radius" it appears only if the planner passes `radius_km=130`.

**OD2. Project expected events before they are announced?**
*Recommend:* yes, `status=expected` with `date_precision=month`, derived from at least 2 prior years.
*Worked example:* Dec 2026, planning a June 2027 trip. *Without* projection: FynArts is missing, and the planner may book the trip for the wrong week. *With* projection: "FynArts, expected June 2027 (held in June in 2025 & 2026), dates TBC". When the 2027 dates are published, `/changes` shows `expected → confirmed`.

**OD3. Recurring events: store the rule, or materialise occurrences?**
*Recommend (revised after research):* store the rule on the parent Event **and** generate Occurrence rows for a rolling 24-month horizon. This is the PredictHQ approach. Each date can then carry its own status ("the 14 March show is cancelled"), and the query becomes a plain range lookup. The original lean was rule-only with expansion at query time; it's kept as the alternative.
*Worked example:* a Saturday market over an 18-month horizon is 78 rows if materialised. A cancellation on one date is a single exception under the rule approach, and a deleted row under materialisation.

**OD4. Does the agent write events, or submit observations?**
*Recommend:* observations only; the server merges. This keeps dedupe deterministic and makes every change auditable.
*Worked example:* two sources list the same market. Agent-writes gives two events, or a race. Observations gives one event backed by two sources.

**OD5. Interface for agents: plain HTTP + OpenAPI, or also MCP?**
*Recommend:* HTTP + OpenAPI first; add a ~50-line MCP wrapper only if the demo agent struggles with the raw API.

→ OD1 and OD2 are good "questions for the customer" to send back by email.

## 10. How it is checked

**Hand-worked cases (expected results written down *before* building):**

| # | Query / input | Expected |
|---|---|---|
| 1 | Hermanus, 10–17 Sep 2027 | Whale season (season, in range); Country Market on **Sat 11 Sep 2027** only (18 Sep is outside the window); FynArts **not** returned |
| 2 | Hermanus, any dates | J. Cole (Johannesburg) and Lions v Munster (Ellis Park) **never** returned, because they are outside the radius |
| 3 | Same market seen on tourism site + organiser page | **One** event, two linked observations |
| 4 | Query in Jan 2027, return Jul 2027 with `/changes?since=2027-01-15` | FynArts shows `expected → confirmed`, with the new dates |
| 5 | Source says "every Saturday" with no year | Recurring rule, **not** one date in the wrong year |

**Ongoing measurement:**
- A **golden set** of ~25 hand-verified Hermanus events (built from your own research). Measure extraction precision and recall, plus field accuracy for **dates in particular**.
- Every observation records `extractor_version` (model + prompt hash). After a change, re-run against stored page snapshots and **diff the results**. This answers the brief's "go back and see what effect a change had".
- Tracer-bullet checks on the known 5%: DD/MM vs MM/DD dates, inferring the year from "Saturday 14th", time zone (SAST), invented events (every event must quote its source excerpt verbatim, and the check fails if that excerpt isn't in the page).

## 11. Scale and cost (to firm up)

- Data volume is tiny: hundreds to low thousands of events per place. The overlap query uses an index on `(place, earliest_start)`, costing O(log n + k). Dedupe on write uses blocking (same place + overlapping dates + title similarity): O(candidates), not O(n²).
- The cost driver is **LLM extraction tokens**, which scale with (sources × pages × page size) per run, *not* with the number of queries. Cut it by skipping pages whose `content_hash` is unchanged since the last run, so most weekly runs process only changed pages.
- Weekly run estimate (research/02, prices verified on platform.claude.com on 30 Nov 2026): Haiku 5.5 costs $0.10 in / $0.50 out per MTok for prompts under 100k tokens, and Sonnet 5.5 costs $2 / $10. The Batch API halves both. Assume ~50 pages, ~20 of them changed and sent to Haiku, plus ~15 Sonnet reviews: **≈ $0.20/week**, and still under $3 at 10× that. **Keep each extraction prompt under 100k tokens** (Haiku's price rises 5× above that), and use short per-source runs rather than one long agent loop. A long loop could multiply input tokens 5–20× (an estimate, not verified).

## 12. Execution plan (sized by risk)

Your time budget is ~2 h. Claude's build time runs separately.

| Step | Your time | Risk addressed |
|---|---|---|
| 0. Set up the repo, CLAUDE.md (principles + decisions), a skill for "extract events from a page", session logging on | 10 min | Process evidence (they explicitly assess this) |
| 1. **Research pass:** read 5–8 sources, plus a 1–2 iteration raw prompt prototype ("what's on in Hermanus in Sep 2027?"). Note what it gets wrong | 25 min | Domain understanding; finds the real 5% failures |
| 2. Email the open questions (OD1, OD2) | 5 min | Design-changing unknowns |
| 3. **Pen and paper:** data model + time kinds + API, *by you*, then photograph it | 20 min | Required deliverable; ownership |
| 4. **Tracer bullet:** schema → 1 source → ingest agent → overlap query → hand case #1 passes | 20 min (Claude builds) | Highest risk: time model + extraction accuracy |
| 5. Widen: more sources in parallel agents, dedupe, `/changes`, golden set + eval diff | 20 min | Correctness at breadth |
| 6. Planner demo: Claude + API for 2–3 traveller personas | 10 min | Proves "agent-friendly" |
| 7. Write-up (their skeleton) + cost numbers | 20 min | The deliverable that matters most |

## 13. What I need from you next

1. React to the problem framing (§1) and the time taxonomy (§2). Is this the problem you see?
2. Your instinct on OD1 (scope) and OD2 (projected events).
3. Language preference: Python/FastAPI (in their stack; my recommendation) or TypeScript.
4. Whether to start the research pass (step 1) now, with parallel agents surveying sources while you do your own reading.

---

## 14. Research update (30 Nov 2026)

Three parallel research agents wrote cited reports in `docs/research/`. I re-checked their key claims against the original sources myself: the FynArts 2027 dates, the Whale Festival 2026 dates, the municipal PDF rows and the model prices are all confirmed.

| Finding | Source | Design change |
|---|---|---|
| PredictHQ models a parent series plus one row per dated instance, with a `predicted` state and a date-confidence score | 01 | Event + Occurrence tables; `projected` status (§3, OD3) |
| PredictHQ never hard-deletes: `deleted_reason`, `duplicate_of_id`. schema.org uses `previousStartDate` | 01 | Soft deletes; `previous_start` on reschedule |
| EDTF (ISO 8601-2) can write "2027-06" and "2027-06~". No standard covers a yearless season | 01 | `edtf` field on Occurrence; seasons as month_from/month_to |
| Consumers pull changes everywhere (`updated.gte`, `modified-since`); nobody provides field-level diffs | 01 | Our `/changes` with field-level diffs is a step beyond prior art |
| Structured output gives valid JSON, not correct values. Best time normalisation is ~0.62 accuracy | 02 | Verbatim-evidence check + date validators (weekday matches date, range, year) are mandatory |
| Fingerprint each page's main text and skip the LLM when unchanged; mark removed only after 2 consecutive misses | 02 | Added to ingestion rules |
| Dedup: match on date + venue, fuzzy-match titles (RapidFuzz), LLM judge only for unclear cases | 02 | Server-side merge design confirmed |
| Best regional data sits in a municipal PDF. Only 3 events had published 2027 dates as of 30 Nov 2026 | 03 | Projection from prior years is **essential**, not optional (OD2 → strong yes) |
| Real conflicts between sources (Kalfiefees 5–10 vs 1–10 Aug; Country Market hours) | 03 | Per-field provenance + source precedence; surface conflicts in `/review` |
| Kalfiefees robots.txt blocks AI agents | 03 | Per-source fetch policy (allow / deny / manual entry) |
| Dates written as "1st Friday of the month", "Dec", lists that cross the Dec→Jan boundary, year only in the document header | 03 | Golden-set cases for each pattern |

**Golden set:** the 28 seed events in research/03 (§2), filtered to those marked verified. These are the starting set of hand-checked expected results.
