---
name: source-trust
description: Find and vet event sources for a new area and record trust evidence. Use when scouting an Area. The server computes the trust score from your evidence.
---

# Source Trust (Source Scout)

## Goal
For one pending Area, find **3–10 sources** that list in-scope events (festivals, sport, food & wine, arts, nature seasons, fitness). For each one, record **evidence**. Don't record opinions. Code turns your evidence into a 0–100 trust score, so **never give a score yourself.**

## Privacy
Search with the **area name, location and dates only**. Never include traveller names, preferences or trip descriptions in a search.

## Where to look, in order
1. **National sources already registered** (`GET /sources?scope=national`): Quicket, Computicket, SANParks, provincial tourism boards. Reuse them; don't re-add them.
2. **Official local tourism**: the municipal or regional tourism office's events page or calendar (often a PDF).
3. **Organisers** of the area's known festivals, markets and races (their own domains).
4. **Venues** that host regular events: wine estates, theatres, sports grounds.
5. **Fitness**: parkrun event pages, race calendars.
6. Aggregators and blogs **only** if 1–5 leave a gap. They score low by design.

## Evidence to collect per source
- **authority**: the `kind` (`organiser | official | venue | ticketing | media | aggregator`) and one line saying why. Example: "Own domain of the Hermanus FynArts festival".
- **freshness**: the latest event date it lists, and how many upcoming events it lists.
- **corroboration**: 1–3 events it lists that you **also found on a different, independent source**, with that other URL.
- **robots**: the robots.txt URL you checked, and whether our agent may read the events pages. If ClaudeBot, anthropic-ai or `*` is disallowed for those paths, or the terms forbid automated reading, set `excluded: true` with the reason.
- **sample_events**: 2–3 in-scope events with dates, quoted from the page.

## Submit
```json
POST /sources
{"area_id":"hermanus","name":"Hermanus FynArts","url":"https://www.hermanusfynarts.co.za",
 "scope":"area","kind":"organiser",
 "evidence":{"authority":"Festival's own domain",
   "freshness":{"latest_event":"2027-07-04","upcoming_count":3},
   "corroboration":[{"event":"FynArts 2026","other_url":"https://whalecoast.info/..."}],
   "robots":{"checked":"https://www.hermanusfynarts.co.za/robots.txt","allowed":true},
   "sample_events":[{"name":"FynArts Festival","dates":"24 Jun – 4 Jul 2027","quote":"FynArts Festival: 24 June 2027 – 4 July 2027"}]},
 "excluded":false}
```

## Do not
- Use review sites (Google or TripAdvisor reviews) as trust evidence. They rate venues, not the accuracy of a website's dates.
- Submit social-media pages that need a login. Facebook's terms forbid scraping.
- Submit dead links. Fetch each page once before submitting it.

## Done
3–10 sources submitted, **or** fewer with a note listing which avenues you tried. Remote areas may simply have few sources, and that is a valid result.
