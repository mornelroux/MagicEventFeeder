# Event Feed: design write-up

## 1. The problem

A travel planner wants to show their clients the events happening near the places they'll visit in Southern Africa, during the dates they're there. The hard part is time. A trip is usually started 6 to 18 months ahead, so many events aren't listed yet, and the details of the ones that are can change before the trip. Planners need a place where they can look up events for a location and get **up-to-date information from several sources**, along with **why each event is relevant to this trip and this client**.

**The tension I had to resolve.** Nearby trips shouldn't trigger separate searches: one event should be found, reviewed and stored once, and shared by every trip it matches. That keeps cost down. But each planner also needs to know whether an event has changed *for their trip* since they last looked. So the work has to be shared, while change tracking is per trip. My answer:
- the **event** is stored once, per area;
- the **link between a trip and an event** carries that trip's status: new, seen, changed or removed.

**Why trips drive the work.** Trips can be anywhere in Southern Africa. Collecting everything in a region, for every taste, would mean reviewing events no trip will ever use, which is cost with no value. So only events that fall inside an active trip's radius and dates are collected, reviewed and stored. Areas are created by trips, and overlapping trips share an area, so the same search never runs twice.

**In one sentence:** this is a simple, scalable event feed.

## 2. Architecture: where I started and where it ended

**My original design (v1), which I drew myself in draw.io:**

![My original architecture (v1), drawn in draw.io](diagrams/event-feed-v1-original.png)

**The final architecture (v6), drawn by Claude Code from my decisions.** Three things it shows are designed but not built yet: the weekly trigger (runs are started by hand, one area at a time), starting the Scout automatically when a trip creates an area, and marking an area dormant when its last trip ends.

![Final as-built architecture (v6)](diagrams/event-feed-v6.png)

The four versions in between, and the decision behind each change, are in [04-architecture-history.md](04-architecture-history.md).

## 3. How it works

1. **A planner creates a trip** with one location, a radius and dates.
   - If an existing area covers it, matching events show straight away.
   - Otherwise a new area is created, and a **Source Scout** agent finds sources for it; code scores them. The Scout is built and dry-run tested but has not run live: the four Hermanus sources were seeded from the research.
2. **On each run (intended weekly; started by hand today), Event Finder agents** read each source in each active area, one job per source, in parallel. They submit events with a verbatim quote from the page.
3. **Plain code decides what's kept.** It:
   - fetches the page and checks the quote is on it;
   - validates the dates;
   - geocodes the venue;
   - merges duplicates;
   - scores confidence;
   - keeps the event only if it's inside a trip's radius and dates.
4. **An Event Reviewer** confirms events. It uses the server's recheck of each page, then judges scope, duplicates and conflicts.
5. **A Trip Matcher** (one SQL query) links events to trips and marks them new, changed or removed.
6. **A Trip Tailor**, one job per trip in parallel, ranks each trip's events for that traveller, with a one-line reason each.
7. **Planners read the feed** in the web UI. **AI sessions** (Claude Code, Codex) read the same Planner API through a skill.

## 4. Data model: 7 tables

| Table | Holds |
|---|---|
| `area` | Centre, radius and status (pending / active / dormant). Created by the first trip it covers and shared by overlapping trips |
| `trip` | One location, a radius, dates, the traveller description and age group |
| `event` | What, when, where and price. Stored once, shared by every trip that matches it. Coordinates come from a geocoder, never an LLM |
| `trip_event` | The link between a trip and an event: rank, reason, suitability, and the status new / seen / changed / removed |
| `source` | URL, kind, trust score with its breakdown, robots.txt exclusion, and planner verification |
| `event_source` | The verbatim quote and page behind each event, plus the agent, skill version and model that wrote it |
| `event_change` | Append-only history of every change. Nothing is deleted |

**How the brief's example events would be stored.** Only the market and FynArts rows are in the feed today. The whale season is not captured yet: no seeded source states it.

| Brief example | Stored as |
|---|---|
| J. Cole, 12 Dec | `single` event |
| Saturday country market | `recurring` event, with the recurrence as the source states it ("every Saturday") |
| Theatre show with 81 dates | `run` event with a start and an end |
| Whale season, June–November | `season` event |
| FynArts Festival, June 2027 | `run` event that appears once FynArts publishes the dates |

## 5. Interface and agents

**Two APIs on one FastAPI server.** The full contract is in [03-api-contract.md](03-api-contract.md); the interactive docs are at `/docs`.
- **Planner API**, for the web UI and planning agents. Its key call, **GetTripEvents**, returns everything a screen needs in one response: details, price, confidence with an explanation, rank and reason, new/changed status, and sources with links and quotes.
- **Agent API**, for pipeline agents only. Agents never touch the database.
- **Errors** always say how to fix the request: `{"error": "...", "fix": "..."}`.

**Four agents.** Each is a headless Claude Code job with one skill ([skills](../pipeline/.claude/skills/)):

| Agent | Model | Job |
|---|---|---|
| Source Scout | Sonnet | Finds sources for a new area and records evidence. Code calculates the trust score |
| Event Finder | Haiku | Checks whether the page changed, then extracts in-scope events with a verbatim quote |
| Event Reviewer | Sonnet | Uses the server's recheck, then judges scope, duplicates and conflicts |
| Trip Tailor | Haiku | Ranks every matched event for the traveller, with a reason |

A **planner skill** ([.claude/skills/event-feed-planner](../.claude/skills/event-feed-planner/SKILL.md)) lets any Claude session answer planning questions through the Planner API.

## 6. Principles

Each one is a rule, with what I accept by choosing it.

1. **No source, no event.** Every event carries a verbatim quote that code finds on the page. *I accept:* events that exist only on Facebook or by word of mouth are missed.
2. **Only verified, published facts.** No projected dates, and no inferred recurrence, price or audience. *I accept:* trips far in the future look sparse until organisers publish.
3. **Trips drive the work; store only what trips need.** *I accept:* new trip dates in an existing area need a collection before their events appear.
4. **LLMs at the edges, plain code at the core.** Agents extract, judge and rank. Code fetches, checks, geocodes, deduplicates, scores and matches. *I accept:* more schema up front.
5. **Simple and boring.** Python, FastAPI, SQLite and 7 tables. *I accept:* a single node.

## 7. Decisions made

| Decision | Choice |
|---|---|
| Project future events from previous years? | **No.** Verified facts over coverage |
| Approve sources, or rank them? | **Rank** with a trust score (0–100). A planner can verify a source, which raises its score to at least 80 |
| Multi-stop trips? | **Not for now.** One location per trip |
| Which events are in scope? | Festivals, sport, food & wine, arts, nature seasons, fitness (including parkrun). Church events, civic/municipal business and informal events are out |
| Price? | On every event: free, paid or unknown. Never inferred |
| Run agents in parallel? | Finder and Tailor run in parallel. The Reviewer is one job per area, because duplicate decisions need every candidate in view |

## 8. What has been checked

- **24 automated tests:**
  - the hand-worked matching cases ([01-trip-event-example.md](01-trip-event-example.md));
  - the quote, date and robots checks;
  - scoring;
  - the end-to-end API flow;
  - scheduler dry runs;
  - the evaluator.
- **Write checks against the live web:** an invented FynArts date was rejected; the real one was accepted and geocoded.
- **Live pipeline on real Hermanus sources.** Claude Code compared the 12 events extracted from the municipal events PDF with the PDF text: they match on name, date and venue. I have not re-checked them by hand. The Reviewer later deactivated one of the 12 (Art in the Park). Events outside the trip windows were skipped.
- **Golden-set evaluation** ([eval report](eval/eval-2026-11-30.md)):
  - 13 of 15 expected events found;
  - every found event matches the golden set on kind, category and dates (recurring events are compared on kind and category only);
  - no event that should have been excluded was stored;
  - the golden set was written by Claude Code from the source text and is not yet checked by me (0 of 20 entries).
- **Live runs found and fixed** four bugs:
  - the Reviewer couldn't read PDFs;
  - audience tags were guessed;
  - the scheduler reported "done" when jobs had failed;
  - Claude Code's shell safety check blocked the Tailor's commands.

## 9. Cost and scale

**Models:**
- Haiku for the high-volume Finder and Tailor;
- Sonnet for the Scout and Reviewer, where judgement matters.

**Measured on Hermanus (4 sources, 2 trips):**
- **about $0.04** for a week where no page changed;
- **about $0.35–0.45** for a run that collects or reviews new events. This comes from two runs ($0.42 and $0.34), each with one failed step, so no single clean collect-and-review run has been measured yet.

**Safeguards:** each job has a per-job budget cap, and each run has a run cost cap.

**How it scales:**
- Model cost grows with **active areas × sources**, not with trips or queries.
- Reading the feed makes no model calls.
- The Trip Matcher is an indexed query: O(log n + k) per trip.

## 10. Why this tech

- **Python, FastAPI and SQLite:** Magic Safari's own stack, and simple.
- **Headless Claude Code as the agent runtime:** it is literally "a normal Claude using the API", with skills built in.
- **Static web UI:** built from the approved prototype, with no build step.

## 11. Sources

Four sources are in the feed for Hermanus, chosen from a survey of 18 ([research/03-hermanus-sources.md](research/03-hermanus-sources.md)):
- the Overstrand municipal events sheet (a PDF; the best single source for the region);
- the FynArts, Whale Festival and Country Market organiser sites.

**How sources are chosen:** organisers and official tourism first, then venues and ticketing. Aggregators only fill gaps, and score low. A site whose robots.txt blocks AI agents is excluded (Kalfiefees). Facebook is out: it needs a login and its terms forbid it.

## 12. Open decisions

**1. Should a trip have several stops?** *Recommendation:* not now.
- *Example:* Cape Town for 3 nights, then Hermanus for 2.
- **Without stops:** the planner creates two trips. It works today, but the itinerary isn't one object.
- **With stops:** one trip with two stops, and the matcher runs once per stop. That costs one more table.

**2. Should events be projected from previous years?** *Recommendation:* no.
- *Example:* a trip for 1–4 Oct 2027, viewed today. The Whale Festival was on 2–4 Oct in 2026.
- **With projection:** "Whale Festival, expected early Oct 2027" appears now. It could be the wrong weekend, and the planner books around a guess.
- **Without:** nothing shows until the festival publishes its 2027 dates. Then it appears as *new*, with its source.

**3. Should the Reviewer run in parallel?** *Recommendation:* only when the queue is large (more than about 20 events).
- *Example:* a new area's first collection of about 150 events.
- **One job:** every possible duplicate is in view, but the job is slow.
- **Parallel jobs:** code first groups possible duplicates, and each group gets its own job. It is faster, and it needs more code.

## 13. Cases worked by hand

Expected results were written before the matcher ([01-trip-event-example.md](01-trip-event-example.md), section 4; `tests/test_matcher.py`). That document predates v3, so its schema is older than the code; the cases and expected results still hold.

| Case | Expected | Result |
|---|---|---|
| Trip 1: Hermanus, 10 km, 18–24 Sep 2027 | Market, whale season and Fernkloof Flower Show. Not Stanford in Bloom (21 km away) | Pass |
| Trip 2: Stanford, 25 km, 1–7 Oct 2027 | Market, whale season, Wine & Cheese and Whale Festival. Shared events are stored once | Pass |
| Revisit after Wine & Cheese moves to 9 Oct and the Whale Festival changes | Wine & Cheese shows as *removed*, Whale Festival as *changed* | Pass |

**How I'd measure a change:** every write records the agent, skill version and model. After changing a skill or model, I rerun the area and run `uv run python -m app.eval`, which reports recall and field accuracy by skill version.

**The two golden-set misses:**
- **Whale season:** no seeded source states it. This is a coverage gap.
- **Art in the Park:** the Finder's quote didn't name the event, so the Reviewer deactivated it. The skill now asks for the whole line; that change has not been re-run yet.

## 14. Execution plan

Built in this order, highest risk first: the time model and matcher, the write checks, the end-to-end API test, the scheduler with dry runs, live runs, then the UI.

| Next step | Risk it addresses | Size |
|---|---|---|
| Check the 20 golden entries by hand | The evaluation rests on Claude's reading | Small |
| Run the Source Scout live on Hoedspruit | The trip-driven design is untested outside Hermanus | Small, under $1 |
| Add a whale-season source | A brief example is not captured | Small |
| Collect for new trip dates even when a page is unchanged | A new trip in an existing area gets no new events today | Small |
| A weekly job over all active areas; mark areas dormant | Runs are started by hand | Small |
| Automated persona tests for the Tailor | Ranking quality can regress unnoticed | Medium |

**Weekly cost at scale (an estimate, not measured):** 40 active areas, with about 5 collecting new events: 40 × $0.04 + 5 × $0.40 ≈ **$3.60 a week**.

## 15. Time and process

- **My time:** about 3–4 hours, over the 2-hour benchmark.
- **Pen-and-paper notes:** photos are attached to my email reply. My v1 diagram in this repo was drawn in draw.io.
- **Agent setup:** [CLAUDE.md](../CLAUDE.md), [AGENTS.md](../AGENTS.md), the runtime skills in [pipeline/.claude/skills/](../pipeline/.claude/skills/) and the planner skill.
