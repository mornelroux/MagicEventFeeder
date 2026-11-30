---
name: event-feed-api
description: How to read and write Event Feed data through its Agent API. Use for every data operation in the pipeline; never touch the database or files directly.
---

# Event Feed Agent API

Base URL: given in your task (default `http://localhost:8000`). Every request sends the headers `X-Agent`, `X-Skill-Version` and `X-Model` with the values given in your task. The server stores them with every write, so changes can be compared over time.

## Rules
- **This API is the only way to touch data.** Don't read or write the database, and don't write files.
- Send JSON and read JSON. Use `curl -sS -H "X-Agent: …" -H "X-Skill-Version: …" -H "X-Model: …" -H "Content-Type: application/json"`.
- **Errors explain how to fix the request**: `{"error": "...", "fix": "..."}`. Apply the `fix` and retry **once**. If it fails again, stop and report.
- Writes are safe to repeat. Posting the same event twice returns `duplicate`, not an error.
- `429` or `503`: wait 10 s and retry once.

## Writing curl commands (the shell safety check blocks anything else)
- **One `curl` call per request.** No loops, no `&&` chains, no shell variables, no `$(...)`, no `xargs`.
- Put the JSON body in **single quotes** on one line: `curl -sS -X PUT -H "Content-Type: application/json" ... 'http://.../trip-events/t_1/e_2/rank' -d '{"rank": 1, "reason": "...", "suitability": "ok"}'`.
- Put the **URL in single quotes** too, with real ids filled in. Never use placeholder braces like `{id}` or brace expansion like `{a,b}` in a command.
- If a reason contains an apostrophe, rephrase it ("does not" instead of "doesn't"), so it stays inside the single quotes.
- If a command is refused, don't retry the same shape: simplify it to the pattern above.

## Endpoints
| Call | Use |
|---|---|
| `GET /areas?status=pending` | Areas waiting for scouting |
| `GET /areas/{id}/windows` | The trip date ranges for an area: `[{"from":"2027-06-20","to":"2027-07-05"}]` |
| `GET /sources?area={id}` / `?scope=national` / `GET /sources/{id}` | Sources to read |
| `POST /sources/{id}/page-check` | `{"page_url": "…"}` (optional) → `{"result": "changed" \| "unchanged"}`. Call before extracting |
| `POST /sources` | Submit a candidate source with trust evidence (see `source-trust`) |
| `POST /events` | Submit one extracted event (see `event-extraction`). Returns `created` \| `updated` \| `duplicate` \| `rejected` + reason |
| `GET /events?status=unverified&area={id}` | Review queue |
| `POST /events/{id}/recheck` | Server re-reads every page behind the event and reports whether each quote is still on it |
| `PATCH /events/{id}` | Reviewer changes: `status`, `merge_into`, `category`, `note` |
| `GET /trip-events?needs_rank&trip={id}` | Trip profile + concise events to rank |
| `POST /areas/{id}/match` | Re-run trip matching (the scheduler does this; agents rarely need it) |
| `PUT /trip-events/{trip_id}/{event_id}/rank` | `{"rank": 1, "reason": "...", "suitability": "ok" \| "poor"}` |

## When the server rejects a write
`rejected` means a server check failed. Common reasons:
- `quote_not_on_page`: the quote isn't on the page character for character
- `date_invalid`, `year_out_of_range`, `date_in_past`
- `outside_windows`: no trip covers that place and date (expected for many events; just move on)
- `out_of_scope`: category not in the list
- `page_unreachable`, `geocode_failed`, `source_excluded`

Read the reason. Fix your extraction only if the source supports the fix. **Never change a value just to get past a check.**
