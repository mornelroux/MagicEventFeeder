---
name: event-review
description: Verify unverified events, merge duplicates and record source conflicts. Use in Event Reviewer jobs after the Finders finish for an area.
---

# Event Review (Event Reviewer)

## Goal
Clear the review queue for one area (`GET /events?status=unverified&area={id}`). Every event ends up `active`, `cancelled` or `inactive`, or merged into another event.

## For each event
1. **Recheck the evidence with `POST /events/{id}/recheck`.** The server re-reads every page behind the event and reports whether each quote is still on it. Don't fetch or parse pages (or PDFs) yourself; the server does that. Then judge: does the quote actually support the name, dates and price?
   - All quotes found and they support the event → `active`.
   - The page says cancelled → `cancelled`, with the quote in `note`.
   - Quote no longer on the page, or the page is gone → `inactive`, with the reason.
   - The recheck returns `context`: the page text around each quote. If a quote doesn't name the event itself (e.g. "venue 1st Sunday of the month"), look in `context`. If the event name is right next to the quote there, the evidence is fine: keep it `active` and say so in `note`. Deactivate only if the name isn't nearby.
2. **Scope check.** Is it really one of: festival, sport, food & wine, arts, nature season, fitness? Church, civic or informal → `inactive`, `note: "out of scope: <why>"`. Fix a wrong category with `category`.
3. **Duplicates.** Same event from another source (same or similar name, overlapping dates, same town)? `merge_into` the record backed by the **higher-precedence source**:
   organiser > official/municipal > venue > ticketing > media > aggregator.
   Names in Afrikaans and English can describe the same event ("Kunstefees" = arts festival).
4. **Conflicts.** Do sources disagree on dates, times or price (e.g. Kalfiefees 5–10 vs 1–10 Aug)?
   - Keep the higher-precedence value.
   - **Record the conflict** in `note` with both values and both URLs. The server lowers confidence.
   - Never resolve a conflict silently.

## Do not
- Delete anything. There is no delete: use `inactive`.
- Change a date or price without a quote from a page that supports it.
- Re-extract or re-read pages. The Finder extracts and the server rechecks; you judge.

## Done
The queue for the area is empty. Report: activated / cancelled / inactive / merged / conflicts recorded.
