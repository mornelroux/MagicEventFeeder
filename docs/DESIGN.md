# Event Feed: design write-up

> **Draft for me to make my own.** Claude Code drafted this from the design work in this repo. Before submitting, I rewrite it in my own words and fill in every `[ME: …]` placeholder. Every number in it comes from a test, a live run or a fetched pricing page, and each says which.

## 1. Summary

A travel planner wants to know **what is on, during this traveller's stay, that this traveller would care about, and how sure we are**. They ask 6–18 months before the trip and look again months later.

The feed is built around that question:
- **Trips drive the work.** Creating a trip with one location, a radius and dates either reuses an existing *area* or creates a new one. A Source Scout agent finds and scores sources for each new area.
- **Agents collect; code decides.** Each week, Finder agents read each source in each active area and submit events with a verbatim quote. Plain code fetches the page and checks the quote is on it, validates dates, geocodes the venue, removes duplicates and scores confidence. An event is **kept only if it falls inside a trip's radius and dates**.
- **Agents judge.** A Reviewer agent confirms events using the server's recheck. A Tailor agent ranks each trip's events for its traveller, with a one-line reason each.
- **Two equal ways in.** Planners use a web UI. AI sessions (Claude Code, Codex) use the same Planner API through a skill.

It runs today, end to end, on real Hermanus sources. Measured cost: **about $0.04 for a week where nothing changed, about $0.40 for a week that collects new events.**

## 2. Data model, interface and agents

**Data model: 7 tables (SQLite)** ([diagram](diagrams/event-feed-v6.png))

| Table | Holds | Why it exists |
|---|---|---|
| `area` | centre, radius, status (pending / active / dormant) | Shared unit of work, so overlapping trips never repeat a search |
| `trip` | one location, radius, dates, traveller description, age group | The demand. It decides which areas and dates get collected |
| `event` | what, when (`kind`: single / recurring / run / season, `start`, `end`, recurrence as the source states it, date precision), where (`lat`, `lng`, set by a geocoder, never by an LLM), price (free / paid / unknown), confidence, status | Stored once, shared by every trip that matches it |
| `trip_event` | junction: rank, reason, suitability, status (new / seen / changed / removed) | A many-to-many link. Status powers "what changed since I last looked" |
| `source` | URL, kind, trust score and breakdown, robots.txt exclusion, planner verification | Sources are **ranked, not approved** |
| `event_source` | verbatim quote, page URL, and the agent, skill version and model that wrote it | The evidence behind each event, and the record that lets runs be compared over time |
| `event_change` | field, old → new, source, agent | Append-only history. Nothing is deleted |

**The four time shapes in one model:**
- J. Cole on 12 Dec is `single`.
- The Saturday market is `recurring` ("every Saturday", as the source states it).
- An 81-date theatre show is a `run` with a start and an end.
- "Whales, June–November" is a `season`.
- The FynArts Festival in June 2027 is a `run` that only appears once FynArts publishes its dates.

**Interface: two APIs on one FastAPI server** ([contract](03-api-contract.md); OpenAPI at `/docs`)
- **Planner API** (web UI and planning agents): CreateTrip, UpdateTrip and GetTripEvents. GetTripEvents returns everything a screen needs in one response: details, price, confidence with an explanation, rank and reason, new/changed status, and sources with links and quotes. Also GetEventDetails (with history), MarkTripViewed, Verify/UnverifySource, and RefreshTrip / GetPipelineRun (demo only).
- **Agent API** (pipeline agents only). Agents never touch the database. Every write carries `X-Agent`, `X-Skill-Version` and `X-Model`.
- Every error says how to fix the request: `{"error": "...", "fix": "..."}`.

**Agents: headless Claude Code jobs, one skill each** ([skills](../pipeline/.claude/skills/), [spec](02-agent-pipeline-spec.md))

| Agent | Runs | Model | What it does | What it may not do |
|---|---|---|---|---|
| Source Scout | Once per new area | Sonnet | Finds sources and records evidence for each trust check | Score sources (code does), put traveller details in searches |
| Event Finder | Weekly, one job per source, in parallel | Haiku | Checks whether the page changed; extracts in-scope events with a verbatim quote | Invent dates, years, prices, recurrences or audiences; produce coordinates |
| Event Reviewer | After the Finders, one job per area | Sonnet | Uses the server's recheck; judges scope, duplicates and conflicts | Read pages itself, delete anything, settle conflicts silently |
| Trip Tailor | One job per trip with changes, in parallel | Haiku | Ranks every matched event with a reason tied to the traveller | Drop events, penalise price, stereotype |

A Planner skill ([.claude/skills/event-feed-planner](../.claude/skills/event-feed-planner/SKILL.md)) lets any Claude session answer planning questions through the Planner API. In a test, a Haiku session answered "what's on for the Miller trip" with sources and quotes for about $0.01.

## 3. Principles: each one is a rule and what I accept by choosing it

1. **No source, no event.** Every event has a verbatim quote that code finds on the page. *I accept:* events that exist only on Facebook or by word of mouth are missed.
2. **Only verified, published facts.** No projected dates, and no inferred recurrence, price or audience. *I accept:* trips far in the future look sparse. The June 2027 trip has 2 events today, and more appear as *new* as organisers publish.
3. **Trips drive the work; store only what trips need.** *I accept:* new trip dates in an existing area need a targeted collection before their events appear.
4. **LLMs at the edges, plain code at the core.** Agents extract, judge and rank. Code fetches, checks, geocodes, deduplicates, scores and matches. *I accept:* more schema up front, and a server that has to read PDFs.
5. **Simple and boring.** Python, FastAPI, SQLite, 7 tables, a static UI with no build step. *I accept:* a single node. Scaling out is a problem I don't have yet.

## 4. Open decisions: question, recommendation, and one example worked both ways

**1. Should a trip have several stops?**
*Recommendation:* not now. Add a `trip_stop` table when planners ask for it.
- *Example:* Cape Town for 3 nights, then Hermanus for 2.
- **Without stops:** the planner creates two trips. That works today, but the itinerary isn't one object.
- **With stops:** one trip with two stops, and the matcher runs once per stop. That's one more table and a slightly more complex matcher.

**2. Should the Reviewer run in parallel?**
*Recommendation:* only when the review queue is larger than about 20 events. Code groups the queue into sets of possible duplicates, and each set gets its own job.
- *Example 1:* this week's 13 Hermanus events. One job cost about $0.30 and took a few minutes, which is fine.
- *Example 2:* a new area's first collection of about 150 events. One job takes too long. About 20 groups across 3 parallel jobs finish much faster for similar token cost, and no two jobs can ever see the same duplicate pair.

**3. Should Claude desktop / claude.ai get an MCP server?**
*Recommendation:* not yet. Claude Code (interactive or headless) already uses the API through the skill.
- **Without MCP:** a planner using the Claude desktop app can't reach a local server.
- **With MCP:** they can. It means about 80 lines of code and one more component to maintain.

**4. Should events be projected from previous years?** *Decided: no.* I chose verified facts over coverage.
- *Example:* a trip for 1–4 Oct 2027, viewed today. The Whale Festival was on 2–4 Oct in 2026.
- **With projection:** "Hermanus Whale Festival, expected early Oct 2027" appears now. It could be on the wrong weekend and lead the planner to book around a guess.
- **Without:** nothing shows until the festival publishes its 2027 dates. Then it appears as *new* and verified, with its source.

[ME: say whether I sent these open questions to Magic Safari's internal "customer" by email, and what they answered.]

## 5. How it is checked

**Hand-worked cases, with expected results written before the code** ([01-trip-event-example.md](01-trip-event-example.md); `tests/test_matcher.py`):

| Case | Expected | Result |
|---|---|---|
| Trip 1: Hermanus, 10 km, 18–24 Sep 2027 | Market, whale season, Fernkloof (not Stanford in Bloom: too far) | ✓ |
| Trip 2: Stanford, 25 km, 1–7 Oct 2027 | Market, whale season, Wine & Cheese, Whale Festival (shared events stored once) | ✓ |
| Revisit after a date moves and a festival changes | Wine & Cheese *removed*, Whale Festival *changed* | ✓ |

**Write checks against the real web** (live, 30 Nov 2026):
- An invented FynArts date ("20 June 2027") was **rejected** with `quote_not_on_page`.
- The real date ("24 June 2027 – 4 July 2027") was accepted and geocoded.

**Live pipeline on Hermanus:**
- I checked the 12 events extracted from the municipal PDF against the PDF itself. All 12 match on name, date, venue, and the year from the sheet's header.
- Out-of-window events (26 Dec cricket, 31 Dec boat race) were correctly skipped.

**Persona check** (spec §6). For the family with two children under 5:
- the market and the Christmas Lights rank above the Stanford 100 Miler, which is flagged a *poor* fit;
- every reason names a fact about the trip.

**Golden set** ([tests/golden/hermanus.json](../tests/golden/hermanus.json); `uv run python -m app.eval`; report in [eval/](eval/)):
- **What it holds:** 15 events that must be found and 5 that must **not** be stored (outside every trip window, or in the past). All 20 come from the source text.
- **Results:**
  - recall **13/15**;
  - field accuracy (kind, category, dates) **13/13**;
  - false inclusions **0**;
  - unexpected events **0**.
- **The two misses are both informative:**
  - **Whale season** has no seeded source that states it (whalecoast.info's homepage isn't a source yet). That's a coverage gap, not an extraction error.
  - **Art in the Park** was extracted, then deactivated by the Reviewer. The Finder's quote ("venue 1st Sunday of the month") didn't name the event, and the recheck gave the Reviewer no surrounding text.
  - *Fix:* the recheck now returns the text around the quote, and the Finder skill now asks for the whole line, including the name. The effect shows up as a new skill version in the next evaluation.
- [ME: I re-checked every golden entry by hand against its source: `human_checked` is true for all 20.]

**Automated:** 24 pytest tests cover:
- the matcher;
- the quote, date and robots checks;
- the scoring rules;
- the end-to-end API flow (rejections, conflicts, verification, revisits, audience tags);
- scheduler dry runs;
- the evaluator itself.

**How I'd improve it and measure the effect of a change:** every write records the agent, skill version and model. To change a skill:
1. Rerun the area.
2. Run the golden-set evaluation.
3. Compare recall, precision and date accuracy by skill version.

Live runs found 4 bugs I wouldn't have found by reading code:
- the Reviewer couldn't read PDFs;
- audience tags were guessed;
- the scheduler reported "done" when jobs had failed;
- the shell safety check blocked the Tailor.

Each fix has a test ([architecture history, v5 → v6](04-architecture-history.md)).

## 6. Scale and cost

**Where cost comes from:** LLM jobs. That's O(active areas × sources) per week, not O(trips) and not O(queries). Reading the feed costs no model calls.

| Part | Cost |
|---|---|
| Trip Matcher, per trip | O(log n + k): indexed range on `(area_id, start, end)`, then a distance check on the k candidates |
| Duplicate check, per event written | O(m), m = events in the area with overlapping dates (the dates narrow the candidates first) |
| Coverage check, per CreateTrip | O(A) over areas. A spatial index only matters at thousands of areas |
| Tailor | O(trips with changes) jobs; ranks are relative only within one trip |
| Storage | Bounded by trip demand: only events that match a trip are kept |

**Models and measured cost** (prices from platform.claude.com, fetched 30 Nov 2026):
- **Prices:** Haiku 5.5 is $0.10 / $0.50 per million input / output tokens for prompts under 100k. Sonnet 5.5 is $2 / $10.
- **Which agent uses which:** Haiku for the high-volume Finder and Tailor; Sonnet for the Scout and Reviewer, where judgement matters.
- **Live Hermanus runs (4 sources, 2 trips):**
  - first collection and review: $0.42;
  - review rerun: $0.34;
  - Tailor only: $0.04–0.05;
  - a week with unchanged pages: about $0.04.
- **Weekly at scale:** 40 active areas, most pages unchanged, about 5 areas collecting new events: roughly 40 × $0.04 + 5 × $0.40 ≈ **$3.60 a week**, under the $5 ceiling.
- **Safeguards:** a per-job `--max-budget-usd` cap and a per-run `MAX_RUN_COST_USD` cap.
- **Total spent on live development runs:** about $0.86.

## 7. Why this tech

- **Python, FastAPI, SQLite:** this is Magic Safari's own stack, and "simple over clever". FastAPI generates the OpenAPI schema agents read. SQLite is enough for thousands of events per area.
- **Headless Claude Code as the agent runtime:** it is literally "a normal Claude using the API". Skills load natively. Each job has a tool allow-list and a budget, so there's almost no framework code.
- **Static web UI (HTML/CSS/JS):** no build step, served by the API server, built from the approved Claude Design prototype.

## 8. Execution plan, as run and as next steps

Built in this order, highest risk first:
1. **Time model and matcher** (hand-worked cases first).
2. **Write checks:** the quote check, dates and robots.txt.
3. **API tracer test.**
4. **Scheduler** with dry runs.
5. **Live runs.**
6. **UI.**

| Next | Risk addressed | Size |
|---|---|---|
| Run the Source Scout live for Hoedspruit | The scaling story is untested live | S, under $1 |
| Add whalecoast.info as a source so the whale season (a brief example) is captured | Gap in coverage | S |
| Automated persona tests for all three personas | Ranking quality regressions | M |
| A "run all active areas" weekly job; areas go dormant when their last trip ends | Operations | S |
| Parallel Reviewer above 20 events | Speed for new areas | M |

## 9. Time

[ME: my own time, end to end, and where it went: reading, research review, pen and paper, design iterations v1–v5, UI review, build supervision, write-up. Claude's build time ran separately.]
