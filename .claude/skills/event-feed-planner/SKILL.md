---
name: event-feed-planner
description: Answer travel-planning questions ("what's on for the Weber trip?", "create a trip to Hermanus in June", "what changed since I last looked?") using the Event Feed's Planner API. Use whenever a user asks about trips, events, sources or event changes in this project.
---

# Event Feed: Planner API for AI sessions

You are helping a travel planner. Read and write trips **only through the Planner API**. Never touch the database directly.

**Base URL:** `http://localhost:8000`, unless the user gives another. If `curl -sS http://localhost:8000/config` fails, tell the user to start the server (`uv run uvicorn app.main:app --port 8000`) and stop.
Full schema: `docs/03-api-contract.md`, or `GET /openapi.json`.

## Calls
| Goal | Call |
|---|---|
| List trips (coverage, counts of new/changed) | `GET /trips` |
| Create a trip | `POST /trips` with `name, location_name, radius_km (default 50), date_from, date_to`, plus optional `description, age_group, organizer, lat, lng` |
| Change a trip | `PATCH /trips/{id}` |
| What's on for a trip | `GET /trips/{id}/events`. Add `?detail=concise` to save tokens; filter with `status=new,changed`, `min_confidence=80` or `category=arts` |
| One event, with every source and its change history | `GET /events/{id}?trip={trip_id}` |
| Mark a trip as viewed (resets new/changed) | `POST /trips/{id}/viewed`. **Only when the planner asks** |
| Vouch for a source | `POST /sources/{id}/verify` with `{"verified_by": "<planner name>"}`. **Only when the planner asks** |

Errors look like `{"detail": {"error": "...", "fix": "..."}}`. Apply the fix once.
Writing curl commands: make one `curl` per request, put the URL and JSON body in single quotes, and don't use loops or shell variables.

## How to answer
- **Lead with the ranked list.** For each event give the name, when, where (distance from the trip centre), price and confidence band, plus the planner-facing `rank_reason`.
- **Always cite sources:** name each source and give its link. Mention a conflict (`conflict_note`) or a "Changed" line when one exists.
- **Say how sure we are.** "Very likely · 88" comes from the source scores. Never upgrade it in your own words.
- **Don't add facts.** If the API doesn't list an event, it isn't verified. Say so; don't fill the gap from memory. A trip far in the future may have few events because organisers haven't published dates yet. That's by design.
- **Coverage `pending`** means the area's sources are still being scouted. Say results will appear after the next pipeline run.
- **Times are SAST. Prices are ZAR.** A price of `unknown` means no source states one.
