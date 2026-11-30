---
name: event-extraction
description: Extract in-scope events with dates, price and verbatim evidence from one source page for an area's trip windows. Use in Event Finder jobs.
---

# Event Extraction (Event Finder)

## Goal
From **one source** for **one area**, post every event that is **in scope** and **overlaps a trip window** (`GET /areas/{id}/windows`). Every field must be backed by the page.

## Scope
**In:** festivals · sport · food & wine · arts · nature seasons · fitness/exercise (parkrun, fun runs, trail runs, cycle races, walks).
**Out:**
- church events (services, bazaars, fêtes)
- civic/municipal business (council meetings, public participation, voting days, notices)
- informal events (pub quizzes, open mic, weekly specials)

Judge by **what the event is, not the venue**: a concert in a church hall is in. If the category is unclear, post it with `notes` explaining why. The Reviewer decides.

## The one rule: quote, don't guess
- `evidence_quote` must be **copied character for character** from the page, and must contain the date (and price, if you give one). Quote **the whole line or sentence, including the event's name** where the page has it: "Hermanus Art in the Park at Hermanus Country Market venue 1st Sunday of the month.", not "venue 1st Sunday of the month.". A quote without the name is weak evidence and may be deactivated. The server checks the quote is on the page and rejects the event if it isn't.
- If the page doesn't say it, the field is `null` or `unknown`. **Never fill a gap from general knowledge.**

## Dates
- Output ISO `YYYY-MM-DD`. Times are local **SAST (UTC+2)**. Ticketing JSON-LD is often in UTC (`05:00Z` means 07:00).
- **Year:** take it from the page. A document header like "EVENTS 2026" counts. If no year is given anywhere, set `notes: "year not stated"` and don't post the event.
- **Month only** ("Dec"): `date_precision: "month"`, with `start` and `end` set to the first and last day of that month.
- **Recurring** ("every Saturday 9am–2pm"): `kind: "recurring"`, `recurrence` set to the source's words, and `start`/`end` set to the part of the trip window where it applies. Only record a recurrence **the source states**.
- **Season** ("whale watching June till November"): `kind: "season"`, `recurrence: "annually, June–November"`, and `start`/`end` set to that season in the window's year. Only when the source states it is annual.
- **Run** ("81 performances, 1 Mar – 30 May"): `kind: "run"`, `start`/`end` set to the first and last date.
- Lists that cross a year ("11 Dec, 18 Dec, 1 Jan & 8 Jan"): the January dates belong to the **next** year.

## Price
- `price_type`: `free` only if the page says free, no charge or similar. `paid` if it gives a price or sells tickets. Otherwise `unknown`.
- `price_min` / `price_max` in ZAR, from stated prices only. `price_note` uses the page's wording. `booking_url` if one is given.

## Audience
`audience_tags` holds only what the page **states**, in its own words: "family-friendly", "kids free", "18+", "all ages", "children welcome". If the page says nothing about who the event is for, send `[]`.
Never infer an audience from the kind of event: a race, a wine tasting or an art walk is not "adults" unless the page says so. The server drops any tag that doesn't appear on the page. The Tailor judges suitability itself.

## Location
Send `venue` and `town` as **text**. Never send coordinates; the server geocodes.

## Post one event
```json
POST /events
{"source_id":"src_fynarts","area_id":"hermanus","page_url":"https://www.hermanusfynarts.co.za",
 "name":"Hermanus FynArts Festival","summary":"Ten-day arts festival: music, exhibitions, talks.",
 "category":"arts","kind":"run","start":"2027-06-24","end":"2027-07-04","start_time":null,
 "date_precision":"day","recurrence":null,"venue":"Various venues","town":"Hermanus",
 "price_type":"unknown","price_min":null,"price_max":null,"price_note":null,"booking_url":null,
 "audience_tags":[],"evidence_quote":"FynArts Festival:  24 June 2027 – 4 July 2027","notes":null}
```
(`price_type` is `unknown` because this page states no price. Set `paid` only when the page gives a price or sells tickets.)

## Efficiency
- First call `POST /sources/{id}/page-check`. If it returns `unchanged`, the page is the same as last run: stop and report `unchanged`.
- Skip events outside every window **before** posting them.

## Done
Every in-scope, in-window event on the source has been posted. Report counts: posted / duplicate / rejected (with reasons).
