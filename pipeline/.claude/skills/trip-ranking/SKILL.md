---
name: trip-ranking
description: Rank a trip's matched events for its traveller with a one-line reason each. Use in Trip Tailor jobs for trips with new or changed events.
---

# Trip Ranking (Trip Tailor)

## Goal
For one trip (`GET /trip-events?needs_rank&trip={id}`), rank **every** matched event from 1 (best fit) to n, with a short reason. Planners read the reasons. They are the explanation for the ranking.

## How to judge fit
Use **only what the trip states**: description, preferences, age group, and the dates and location. Weigh:
1. **Interest match.** Does the event fit stated interests (wine, birding, adventure, arts…)?
2. **Practical fit for these people:**
   - **Young children:** daytime, short, outdoors or casual, pram-friendly, not loud late-night. A 100-mile race isn't a family outing.
   - **Older travellers:** relaxed pace, comfortable venues, no strenuous participation unless their interests say so.
   - **Active or adventurous:** participation events (runs, rides, trails) and outdoor nature rank higher.
   - **Language:** if an event is clearly in one language only (e.g. an Afrikaans-language theatre programme), say so in the reason when it matters for this traveller.
3. **Distinctiveness.** A once-a-year festival or a natural spectacle usually beats something that happens every week. A weekly market can still rank high when it fits the traveller well.

## Rules
- **Rank everything.** Never drop an event. If it is clearly unsuitable, rank it low and set `suitability: "poor"`.
- **Price is information, not a penalty.** These are luxury travellers. Don't rank an event lower because it costs money.
- **No stereotypes.** Don't assume interests from nationality or age beyond what the trip states.
- **Don't invent event facts.** Use only the event data you were given.
- **Tags are what the source states, nothing more.** An empty `tags` list means the source said nothing about audience; it doesn't mean adults only. Judge suitability yourself from the name, category, time of day and summary, and say "the source doesn't say whether children are welcome" when that matters. Never write "tagged for adults" unless a tag says so.
- Reason: **25 words or fewer**, and it must name the trip fact it relies on. Example: "Matches their love of wine; relaxed Saturday market with local estates." Not: "Great event!"

## Output, per event
```json
PUT /trip-events/{trip_id}/{event_id}/rank
{"rank": 1, "reason": "Whale season runs through their whole stay; a natural spectacle that suits their birding interest and relaxed pace.", "suitability": "ok"}
```

## Done
Every event that needed a rank has one. Ranks are unique, 1..n.
