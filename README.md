# MagicEventFeeder

A verified event feed for luxury travel planners. A planner creates a trip (one location, radius and dates) and gets the events on during it, ranked for that traveller. Each event comes with its price, a confidence score and the sources that state it, each with a verbatim quote.

It can be used two ways: by **people in the web UI** and by **AI sessions (Claude, Codex) through the same API**.

| Read | For |
|---|---|
| [docs/04-architecture-history.md](docs/04-architecture-history.md) | How the architecture went from my own v1 (drawn in draw.io) to the as-built v6, and why |
| [docs/diagrams/event-feed-v6.png](docs/diagrams/event-feed-v6.png) | Current architecture |
| [docs/03-api-contract.md](docs/03-api-contract.md) | Both APIs (also live at `/docs` and `/openapi.json`) |
| [docs/02-agent-pipeline-spec.md](docs/02-agent-pipeline-spec.md) | The four pipeline agents, scope, price, personas and checks |
| [docs/research/](docs/research/) | Cited research: prior art, LLM extraction, Hermanus sources |
| [docs/design-prototype/screens/](docs/design-prototype/screens/) | The approved UI prototype screens (Claude Design) |
| [docs/DESIGN.md](docs/DESIGN.md) | The design write-up |
| [CLAUDE.md](CLAUDE.md) | Principles and rules for Claude working on this repo |

---

## 1. Start it

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). The pipeline also needs [Claude Code](https://claude.com/claude-code), signed in with `claude auth login`.

```bash
uv sync
uv run python -m app.seed --sources
ENABLE_DEMO_ENDPOINTS=1 uv run uvicorn app.main:app --port 8000
```
- The seed step creates three persona trips and adds four Hermanus sources taken from the research pass.
- `ENABLE_DEMO_ENDPOINTS=1` switches on the demo pipeline screen. Leave it out in production.

Then:
- **Web UI:** http://localhost:8000
- **Interactive API docs:** http://localhost:8000/docs
- **OpenAPI schema:** http://localhost:8000/openapi.json

## 2. Collect events (the agent pipeline)

```bash
EVENT_FEED_API=http://localhost:8000 uv run python -m pipeline.run --area a_hermanus-western-cape
```
- This runs Scout (new areas only) → Finder per source (parallel) → Reviewer → Matcher → Tailor per trip (parallel). Each agent is a headless Claude Code job with one skill from [pipeline/.claude/skills/](pipeline/.claude/skills/), and it uses **only** the Agent API.
- Run it weekly for each area that has an upcoming trip. In the web UI, **Refresh events (demo)** starts the same run and shows its progress.
- **Cost controls:** each job has `--max-budget-usd`, and `MAX_RUN_COST_USD` caps the run (default $2). `--dry-run` makes no model calls.
- **Measured cost:** about **$0.04** for a run where no page changed, and about **$0.35–0.45** for one that collects or reviews new events.

## 3. Use it from the web UI

1. **Trips:** create a trip with a location, radius, dates and a traveller description. If an area already covers the trip, its events appear straight away; otherwise the trip shows *Coverage pending* until its sources have been scouted.
2. **Trip events:** events ranked for that traveller, with the reason, price, confidence band, *New* / *Changed* badges and source links. Filter by New, Changed or Very likely. **Mark as viewed** resets the badges.
3. **Event detail:** every source with its quote and score breakdown, conflicts, and the full change history. **Verify source** lets a planner vouch for a site.
4. **Pipeline run (demo):** start a refresh and watch each agent step, the counts, the cost and the log.

## 4. Use it from an AI session

The Planner API is the same one the web UI uses: plain HTTP with JSON. Errors always say how to fix the request: `{"detail": {"error", "fix"}}`.

**Claude Code (recommended).** With the server running, open Claude Code in this folder:
```bash
claude
```
Then ask, for example: *"What's on for the Weber trip?"*, *"Create a trip to Hermanus for 20–27 June 2027 for a family with teenagers"* or *"What changed since I last looked at the Miller trip?"*
- The project skill [.claude/skills/event-feed-planner](.claude/skills/event-feed-planner/SKILL.md) loads automatically. It tells Claude which calls to make, to cite every source, and never to add events from memory.
- Tested: a Haiku session answered "what's on for the Miller trip" with ranked events, links and quotes for about $0.01.

**One-off or scripted (headless):**
```bash
claude -p "What's on for the Miller family trip? Cite sources." --allowedTools Skill "Bash(curl:*)"
```

**Codex or another agent:** point it at [AGENTS.md](AGENTS.md). It links the same skill and the OpenAPI schema at `/openapi.json`.

**Any HTTP client:**
```bash
curl -s localhost:8000/trips
curl -s "localhost:8000/trips/<trip_id>/events?detail=concise"
```
Use `detail=concise` for agents: it leaves out long quotes to save tokens.

## 5. Check it against the golden set

```bash
uv run python -m app.eval --write docs/eval
```
This compares stored events with the expected results in [tests/golden/hermanus.json](tests/golden/hermanus.json). Claude Code read the expected results from the source text; they are not yet checked by a human (the report shows how many are). It reports recall, field accuracy, false inclusions and unexpected events, grouped by skill version and model, so you can see what a skill or model change did. Latest report: [docs/eval/](docs/eval/).

## 6. Tests

```bash
EVENT_FEED_DB=:memory: uv run pytest
```
24 tests. They cover:
- the hand-worked matching cases from `docs/01`;
- the quote, date and robots checks;
- the scoring rules;
- the end-to-end API flow (trip → source → event → review → match → planner view, plus rejections, conflicts, verification, revisits and audience tags);
- dry runs of the scheduler;
- the golden-set evaluator.

## Layout

```
app/        FastAPI server: Planner API, Agent API, write checks, scoring, matcher (plain code, no LLM)
pipeline/   scheduler + runtime agent skills (pipeline/.claude/skills)
web/        planner web UI (static HTML/CSS/JS; ?mock=1 runs it without the server)
tests/      pytest suite
docs/       design, research, diagrams v1–v6, prototype, API contract
.claude/    the planner skill for Claude sessions
```
