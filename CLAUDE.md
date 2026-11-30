# Event Feed: Magic Safari homework

An event feed for luxury travel planners. A planner creates a trip (one location, radius, dates) and gets the **verified** events on during that trip (festivals, sport, food & wine, arts, nature seasons, fitness), each with price, sources and a ranking for that traveller. Hermanus, South Africa is the first area; the design must scale to Southern Africa.

## Read first
- `docs/diagrams/event-feed-v6.drawio`: current, as-built model (7 tables, 2 APIs, 4 agents)
- `docs/04-architecture-history.md`: v1 (the owner's own design, drawn in draw.io) to v6, with the decisions behind each change
- `docs/02-agent-pipeline-spec.md`: agents, scope, price, personas, checks
- `docs/00-preliminary-design-review.md`: the decision blocks at the top override the body
- `docs/01-trip-event-example.md`: hand-worked matching cases
- `docs/research/`: cited research. `03-hermanus-sources.md` is the golden-set source

## Principles (each one is a rule, with the cost we accept)
1. **No source, no event.** Every event has a verbatim quote that code checks against the page. *Accept:* slower ingestion; we miss events that aren't written down anywhere.
2. **Only verified, published facts.** No projected dates, no inferred recurrences or prices. *Accept:* sparse results for trips far in the future.
3. **Trips drive work; store only what trips need.** Areas are created from trips. Events are kept only if they match at least one trip's radius and dates. *Accept:* new dates in an existing area need a targeted collection.
4. **LLMs at the edges, plain code at the core.** Agents extract, judge and rank. Code does dates, deduplication, coordinates, scores and matching. *Accept:* more schema up front.
5. **Simple, boring stack.** Python 3.12, FastAPI, SQLite. *Accept:* single node. Scaling out is a problem we don't have yet.

## Decisions (don't change without asking)
- One location per trip. No multi-stop.
- 7 tables: Trip, TripEvent, Event, Area, Source, EventSource, EventChange. **Don't add tables or components without asking.** Simplicity is a requirement.
- Sources are **ranked** (trust_score 0–100), not approved. Only robots.txt or terms exclude a source.
- Price on every event: `free | paid | unknown`. Never inferred.
- Out of scope: church, civic/municipal business, informal events (pub quizzes).
- Agents touch data **only via the Agent API**. Clients use only the Planner API. `GetTripEvents` returns everything the UI needs in one response.
- Never delete events: deactivate and log to EventChange.
- `RefreshTrip` / `GetPipelineRun` are demo-only (behind `ENABLE_DEMO_ENDPOINTS=1`). A planner verifying a source raises its trust_score to at least 80 and shows a badge.

## Layout
- `app/`: FastAPI server (Planner API, Agent API, write checks, scoring, matcher)
- `pipeline/`: scheduler. `pipeline/.claude/skills/` holds the **runtime agent skills** (event-feed-api, source-trust, event-extraction, event-review, trip-ranking)
- `.claude/skills/event-feed-planner`: lets any Claude session in this repo answer planning questions through the Planner API
- `web/`: planner web UI (static, served at `/`)
- `tests/`: unit tests, hand-worked cases, API tracer, scheduler dry runs
- `docs/`: design, research, diagrams

## Working rules for Claude
- Plan before building; build in thin end-to-end slices. The first slice is: one source → Finder → POST /events → Matcher → GetTripEvents passes the hand-worked case.
- Write the expected result **before** the code (cases in docs/01 and docs/02 §6).
- Verify against ground truth: real pages, the golden set, hand-worked cases. Never by asking a model whether it was right.
- Never put model prices or API fields in code or docs from memory. Check the source.
- Record `agent`, `skill_version` and `model` on every write, so changes can be compared over time.
- Keep the running cost low: Haiku for high volume, Sonnet only where judgement matters. The weekly ceiling is in docs/02 §5.

## Commands
- Install: `uv sync`
- Seed demo data: `uv run python -m app.seed --sources`
- Run the server: `ENABLE_DEMO_ENDPOINTS=1 uv run uvicorn app.main:app --port 8000` (web UI at `/`, API docs at `/docs`)
- Run the pipeline for an area: `EVENT_FEED_API=http://localhost:8000 uv run python -m pipeline.run --area <area_id>` (`--dry-run` makes no model calls)
- Tests: `EVENT_FEED_DB=:memory: uv run pytest`
- Golden-set evaluation: `uv run python -m app.eval --write docs/eval` (after any skill or model change, compare by skill version)
- API contract: `docs/03-api-contract.md`
