# AGENTS.md

Instructions for AI agents (Codex, Claude and others) working in or with this repository.

- **To answer planning questions or create trips**, use the Planner API as described in [.claude/skills/event-feed-planner/SKILL.md](.claude/skills/event-feed-planner/SKILL.md). The schema is at `http://localhost:8000/openapi.json` and in [docs/03-api-contract.md](docs/03-api-contract.md).
- **To work as a pipeline agent** (Scout, Finder, Reviewer or Tailor), follow the matching skill in [pipeline/.claude/skills/](pipeline/.claude/skills/) and use only the Agent API.
- **To change the code**, follow [CLAUDE.md](CLAUDE.md) first: its principles and decisions apply to every agent, not only Claude.
