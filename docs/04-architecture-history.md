# Architecture history: v1 to v6

This page shows how the architecture evolved, why each change was made and who made it.

> **Authorship.** **v1 is my own design.** I drew it myself in draw.io (not on paper) before any Claude-drawn diagram existed, and uploaded the image unchanged ([event-feed-v1-original.png](diagrams/event-feed-v1-original.png); my original draw.io file is [event-feed-v1-original.drawio](diagrams/event-feed-v1-original.drawio)).
> **v2 to v6 were drawn by Claude Code** from my v1 and the decisions I made at each step. The generator scripts are in [diagrams/generators/](diagrams/generators/). Every v2+ diagram marks fields added since v1 with a green **+**.
> The decisions in each step below were mine. Claude proposed options and I chose, rejected or changed them. Where Claude raised an issue I hadn't, it says so.

| Version | Drawn by | Trigger | Tables | Diagram |
|---|---|---|---|---|
| v1 | **Me (draw.io)** | My first design after the research pass | 3 | [png](diagrams/event-feed-v1-original.png) · [drawio](diagrams/event-feed-v1-original.drawio) (my original file) |
| v2 | Claude Code | Claude's review of v1 against the brief | 9 | [png](diagrams/event-feed-v2.png) · [drawio](diagrams/event-feed-v2.drawio) |
| v3 | Claude Code | My feedback: too complex; no anticipated events | 6 | [png](diagrams/event-feed-v3.png) · [drawio](diagrams/event-feed-v3.drawio) |
| v4 | Claude Code | My feedback: must scale to Southern Africa; trips drive the work | 7 | [png](diagrams/event-feed-v4.png) · [drawio](diagrams/event-feed-v4.drawio) |
| v5 | Claude Code | My feedback: web UI needs, price, scope, personas, demo controls | 7 | [png](diagrams/event-feed-v5.png) · [drawio](diagrams/event-feed-v5.drawio) |
| v6 | Claude Code | Building it, and live runs with real agents | 7 | [png](diagrams/event-feed-v6.png) · [drawio](diagrams/event-feed-v6.drawio) |

**v6 is the current architecture.** It matches the code in `app/` and `pipeline/`, except for three things it shows that are designed but not built: the weekly trigger (runs are started by hand, per area), starting the Scout automatically on CreateTrip, and marking areas dormant. The trust score is also recomputed on every write from accepted and rejected writes, not weekly from confirmations. The Source Scout has not run live.

---

## Before v1: framing the problem

Claude's first preliminary design review ([00-preliminary-design-review.md](00-preliminary-design-review.md)) and three parallel research agents ([research/](research/)) settled the framing that every later version keeps:
- **The real question** is "what's on during *this* traveller's stay, and how sure are we?", asked 6–18 months ahead and revisited months later.
- **Events differ mainly in how their time is described**: single, recurring, run, season.

My first sketch had **every API request trigger a fresh search pipeline**. Claude argued for separating collection from answering queries, for four reasons:
- cost would grow with every query;
- an answer would take minutes;
- two planners asking the same question could get different answers;
- "what changed since I last looked" needs a stored baseline to compare against.

I accepted. v1 already uses a weekly trigger.

I also asked how two trips with overlapping radii share events. The answer was a **many-to-many junction table** (`TripEvent`), with events stored once and linked to each trip that matches them ([01-trip-event-example.md](01-trip-event-example.md)). That became the centre of v1.

---

## v1: my own design

![v1](diagrams/event-feed-v1-original.png)

- **API:** CreateTrip, UpdateTripDetails, GetTripEvents, GetEventDetails.
- **Data:** Trip, Event, and a TripEvent junction holding rank and status.
- **Weekly pipeline with three agents:**
  - **Event Finder** searches per trip (skipping events already linked), adds new events as unverified and links them to the trip.
  - **Event Reviewer** removes duplicates, verifies events, logs changes, and deactivates instead of deleting.
  - **Trip Tailor** ranks each trip's events against its description and flags events changed since the planner's last request.

## v1 → v2: Claude's review against the brief

Claude reviewed v1 against the brief and sorted the gaps by how badly each would bite.

| Severity | Gap in v1 | Change in v2 |
|---|---|---|
| Critical | Events had **no location**, so radius matching was impossible | `venue, lat, lng` on Event |
| Critical | One `start/end` can't hold the brief's own examples (weekly market, 81-date run, yearless whale season, festival with dates not yet announced) | `kind` + an **Occurrence** table, one row per dated instance |
| Critical | "Verified" had nothing to check against | **Source** + **Observation** tables with verbatim evidence |
| Major | Searching per trip repeats work for overlapping trips | Collect per place ("coverage areas") |
| Major | Events linked to trips before they were verified | Order: find → verify → link |
| Major | A new trip waits up to a week for results | Instant matching on CreateTrip |
| Major | Agents wrote straight to the database | An **Agent API**; agents never touch tables |
| Major | `last_changes` was one field, not a history | **EventChange** table |
| Major | One `status` column did three jobs | Split into match status and planner status |
| Major | Tailor cost of trips × events every week | Re-rank only what changed |

v2 also added a **Projector**, which generated expected occurrences 24 months ahead from previous years, and a **Run** table.
**Result: 9 tables.** That solved every gap, but at a cost in complexity.

![v2](diagrams/event-feed-v2.png)

## v2 → v3: my decisions to simplify and use verified facts only

**My feedback:** "things have gotten rather complex", and "we will not anticipate any future events, only what is live and can be read from verified sources."

| Decision (mine) | Change | What we accept |
|---|---|---|
| No projection | Projector removed; no `projected` status | Trips far in the future look sparse until organisers publish dates |
| Simplicity first | Occurrence → `start/end/recurrence` on Event. Observation merged into **EventSource** (evidence). Run → a log file. Coverage areas → the Source list. Extra endpoints removed | Less history per page; one row per event |
| Recurrence only as the source states it | "Every Saturday" from the market's own site counts; we never infer a pattern from past years | — |

**Result: 6 tables.**

![v3](diagrams/event-feed-v3.png)

## v3 → v4: my decision that trips drive the work

**My feedback:** Magic Safari covers all of Southern Africa, so trips must be the starting point. Sources should be found per trip location, and only events relevant to trips should be stored.

| Decision (mine) | Change | What we accept |
|---|---|---|
| Trips create the demand | New **Area** table. The first trip outside every existing area creates one; later trips inside it reuse it. Weekly collection covers active areas only | A new area needs scouting before results (minutes to hours) |
| An agent finds sources | New **Source Scout** agent with a `source-trust` skill | — |
| Store only what trips need | Keep an event only if it is inside a trip's radius **and** overlaps that trip's dates. Gaps between trips are not stored | New trip dates in an existing area need a targeted collection |
| Rank sources, don't approve them | `trust_score` 0–100 from authority, freshness, corroboration and extraction quality, calculated by **code** from the Scout's evidence. Shown in bands (Very likely … Unlikely) | Low-trust sources are still used, but labelled |
| One location per trip | No multi-stop itineraries for now | Multi-stop is a named future change |

Claude advised against using **Google or TripAdvisor reviews** as a trust signal: they rate venues, not the accuracy of a website's dates. Claude's refinement, which I agreed to, was to keep the **area** as the shared unit of work, so overlapping trips never repeat a search.

**Result: 7 tables**, and still 7 today.

![v4](diagrams/event-feed-v4.png)

## v4 → v5: my decisions from designing the web UI

| Decision (mine) | Change |
|---|---|
| The web UI must not read the database directly | Planner API moved **inside the server** |
| The UI needs every event with its sources and links in one go | One joined **GetTripEvents** response (avoids one request per event), plus **MarkTripViewed** |
| Show cost | Price on every event: `free \| paid \| unknown` plus a ZAR range, note and booking link, taken only from the source |
| Scope | **In:** festivals, sport, food & wine, arts, nature seasons, fitness (including parkrun). **Out:** church events, civic/municipal business, informal events. Judged by what the event is, not its venue |
| Test personas | A retired German couple (wine, birding), a young US family (two children under 5), adventurous newlyweds (late 20s) |
| Watch the pipeline from the UI | **RefreshTrip + GetPipelineRun**, renamed from "test" to **demo only** |
| Planners can vouch for a source | **VerifySource**: a badge, and trust raised to at least 80 (a conflict still counts against the event) |
| Simplicity (again) | An Areas map screen and `ListAreas` were added, then **removed** at my request |

![v5](diagrams/event-feed-v5.png)

## v5 → v6: what building it and running it live changed

These changes came from the tests and from live runs with real agents against real Hermanus sources (about $0.85 in total). Each fix has a test.

| Found by | Problem | Change in v6 |
|---|---|---|
| Live run | The **Reviewer couldn't read the municipal PDF** with its web tool, so it activated nothing | New `POST /events/{id}/recheck`: the **server** re-reads the pages and confirms the quotes are still there. The Reviewer only judges scope, duplicates and conflicts. Reading pages is plain code's job |
| Live run | 12 of 13 audience tags were **guessed** by the Finder. The skill's own example showed one | Tags are kept only if they appear **on the page** (the server drops the rest). The skill example is fixed, and the Tailor judges suitability itself |
| Live run | The scheduler marked steps "done" when every agent job had failed | The scheduler **checks each step's result**: queue empty, ranks written |
| Live run | Claude Code's shell safety check blocked the Tailor's commands | Explicit safe curl rules in the shared API skill |
| Test-first | A source that **contradicts** an event still earned the "+10, second source agrees" bonus | **−20 if sources conflict, otherwise +10** if a second independent source agrees |
| Test-first | One-second timestamps hid changes logged in the same second as a match | Microsecond timestamps |
| Design | Weekly cost | `POST /sources/{id}/page-check` lets the Finder stop on unchanged pages. **An unchanged weekly run costs about $0.04** |
| Design | Agents shouldn't decide permissions | **robots.txt is checked by the server** when a source is added (it excluded Kalfiefees in tests) |
| My request | Ranking several trips one after another | **One Tailor job per trip, in parallel**. The Reviewer stays one job per area, because duplicate decisions need every candidate in view |
| UI build | The UI was guessing at fields | `confidence.explanation`, `rank_total` and `trip_summary` added to the API |

![v6](diagrams/event-feed-v6.png)

---

## Principles that held from v3 onwards

1. **No source, no event.** Every event carries a verbatim quote that code checks against the page.
2. **Only verified, published facts.** No projection, no inferred recurrence, price or audience.
3. **Trips drive work; store only what trips need.**
4. **LLMs at the edges, plain code at the core.** Agents extract, judge and rank. Code fetches, checks, scores, geocodes, deduplicates and matches.
5. **Simple, boring stack.** Python, FastAPI, SQLite and 7 tables, with no new tables added since v4.
