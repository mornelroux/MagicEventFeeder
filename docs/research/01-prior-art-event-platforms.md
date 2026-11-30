# 01 — Prior art: event data platforms and standards

*Researched 2026-11-30. Every claim links to its source. **[unverified]** marks a claim I could not confirm from primary documentation.*

## TL;DR

- **PredictHQ** is the closest match. Each occurrence is its own event row. A series is a separate "event-group" entity that holds an iCal RRULE. Events whose dates are not confirmed yet are kept as normal rows with `state=predicted`. Duplicates are soft-deleted and point to the surviving row. Changes are pulled by filtering on `updated`.
- **Ticketmaster** shows how to model partial time knowledge with flags: `dateTBD`, `dateTBA`, `timeTBA`, `noSpecificTime` and `approximate`.
- **schema.org and Google** expect one `Event` per performance and say to keep the original `startDate` when an event is postponed. schema.org `Schedule` copies the iCal BYxxx rule parts.
- **EDTF (ISO 8601-2)** can write "June 2027", "about June 2027", "June–November" and even "southern-hemisphere winter". It is the only standard that covers fuzzy dates.

---

## 1. Commercial platforms

### PredictHQ (event intelligence)
- **Model.** Required event fields include `id`, `title`, `category`, `rank`, `start`, `end`, `duration`, `timezone`, `geo`, `place_hierarchies`, `state`, `first_seen` and `updated`. Optional fields include `local_rank`, `phq_attendance`, `predicted_end`, `entities`, `parent_event`, `phq_labels`, `start_date_confidence_score` (1–5) and `location_confidence_score` (1–5) ([search-events](https://docs.predicthq.com/api/events/search-events)).
- **Categories.** Three groups ([categories](https://docs.predicthq.com/getting-started/predicthq-data/event-categories)):
  - *Attendance-based scheduled:* concerts, festivals, performing arts, community and similar.
  - *Non-attendance scheduled:* public holidays, school holidays, observances and similar.
  - *Unscheduled:* severe weather, disasters and similar.
- **Ranks.** `rank` (PHQ Rank) measures global impact. `local_rank` measures impact relative to the local population, so a 5,000-person event ranks higher in a small town. Both use a logarithmic 0–100 scale ([ranks](https://docs.predicthq.com/getting-started/predicthq-data/ranks)). Holidays get fixed ranks (90 national, 70 local) and have no predicted attendance ([non-attendance](https://docs.predicthq.com/getting-started/predicthq-data/event-categories/non-attendance-based-events)).
- **Seasons and observances.** Multi-day observances and public holidays are split into one record per day and carry only a date, no time. Solstices and equinoxes are observances labelled `observance-season`. School holidays are stored as date ranges and published up to three years ahead as `predicted` ([non-attendance](https://docs.predicthq.com/getting-started/predicthq-data/event-categories/non-attendance-based-events)). They have nothing like "whale season" as an open month range.
- **Recurring events.** Each occurrence is its own Event, linked through `entities` to an `event-group` entity. That entity has a `recurring.ical` string containing `DTSTART`, `DURATION` and `RRULE` ([recurring guide](https://docs.predicthq.com/getting-started/guides/date-and-time-guides/working-with-recurring-events)).
- **Unconfirmed future events.** `state` can be `active`, `predicted` or `deleted`. A predicted event has a start date but no confirmed time ([search-events](https://docs.predicthq.com/api/events/search-events)). If a recurrence pattern is consistent enough, PredictHQ generates the next occurrence up to 12 months ahead ([predicted-events blog](https://cf-origin.predicthq.com/blog/see-recurring-events-up-to-a-year-in-advance)). That blog post may be outdated.
- **Deduplication and verification.** Cancelled and postponed events are not states. They appear as `state=deleted` with a `deleted_reason` of `cancelled`, `postponed`, `duplicate` or `invalid` ([search-events](https://docs.predicthq.com/api/events/search-events)). A duplicate keeps a `duplicate_of_id` pointing to the active event. Spam is removed before it reaches the API ([duplicate_of_id](https://cf-origin.predicthq.com/blog/get-to-know-our-duplicate-of-id-field)). PredictHQ says 30–40% of incoming events are spam or duplicates, and that humans check attendance for events ranked above 80 ([blog](https://www.predicthq.com/blog/how-to-make-messy-event-data-more-reliable-for-forecasting-models)). These are vendor claims. Their matching logic is not public.
- **API shape.** `GET` search with filters `active.gte/lte`, `updated.gte/lte`, `state`, `category`, `place.scope` and `within=10km@lat,lon`, paged with `limit`/`offset` ([search-events](https://docs.predicthq.com/api/events/search-events)).

### Ticketmaster Discovery API
- **Model.** Three entity types: `event`, `venue` and `attraction`. Classification is a hierarchy of segment → genre → subGenre ([Discovery v2](https://developer.ticketmaster.com/products-and-docs/apis/discovery-api/v2/)).
- **Partial time knowledge.** `dates.start` has `localDate`, `localTime`, `dateTBD`, `dateTBA`, `timeTBA` and `noSpecificTime`. `dates.end` has an `approximate` flag. `dates.spanMultipleDays` also exists. `dates.status.code` is one of `onsale`, `offsale`, `canceled`, `postponed` or `rescheduled` (same source).
- **Change feed.** None documented. Bulk consumers download per-country Discovery Feed files, refreshed hourly, and compare them themselves ([Discovery Feed](https://developer.ticketmaster.com/products-and-docs/apis/discovery-feed), [FAQ](https://developer.ticketmaster.com/support/faq/)).

### Eventbrite
- Public event search was shut down in December 2019, so Eventbrite is only useful as an organiser-side source ([API docs](https://www.eventbrite.com/platform/api)).
- A series is a parent event (`is_series`) with occurrences added through `/events/{id}/schedules/` (same source).
- Webhooks send a payload containing an `api_url`, and the consumer fetches that URL to get the current state ([webhooks](https://www.eventbrite.co/platform/docs/webhooks)). The action names `event.created`, `event.published`, `event.updated` and `event.unpublished` come from a third-party source ([Microsoft connector](https://learn.microsoft.com/en-us/connectors/eventbrite)) **[unverified in Eventbrite's own docs]**.

### Songkick and Bandsintown
- A Songkick event `status` is `ok`, `cancelled` or `postponed` ([response objects](https://labs.songkick.com/developer/response-objects)).
- The Bandsintown API is read-only and keyed by artist (`/artists/{name}/events`) ([public API](https://artists.bandsintown.com/support/public-api)).
- Both focus on music and have little South African small-town coverage **[unverified; inference]**.

### Google events in Search
- Event markup needs `name`, `startDate` and `location`. Google recommends one `Event` per performance, each with its own URL ([Google event docs](https://developers.google.com/search/docs/appearance/structured-data/event)).
- **Postponed:** keep the original `startDate` until a new date is known.
- **Rescheduled:** update `startDate` and set `previousStartDate`.
- **Cancelled:** change only the status.
- Never remove `startDate`, because Google uses it to identify the event. Updates reach Google through sitemaps and recrawls, which can take days (same source).

### Viator (tours and activities)
- Delta sync uses `/products/modified-since` and `/availability/schedules/modified-since`, with cursor paging of up to 500 records per page. Partners must still check live availability before booking ([Viator guide](https://partnerresources.viator.com/travel-commerce/managing-product-availability-data/)).
- This fits an ongoing activity like whale watching better than a dated event. GetYourGuide was not researched.

---

## 2. Standards for event time

| Standard | What it gives | Source |
|---|---|---|
| **schema.org `Event`** | `startDate` and `endDate` accept a Date **or** a DateTime. Also `eventStatus`, `previousStartDate`, `superEvent`/`subEvent` and `eventSchedule`. An event that uses `eventSchedule` should not also set `startDate`. | [schema.org/Event](https://schema.org/Event) |
| **schema.org `EventStatusType`** | `EventScheduled`, `EventCancelled`, `EventPostponed`, `EventRescheduled`, `EventMovedOnline` | [EventStatusType](https://schema.org/EventStatusType) |
| **schema.org `Schedule`** | `repeatFrequency` (e.g. `P1W`), `byDay` (accepts iCal BYDAY syntax), `byMonth`, `byMonthDay`, `byMonthWeek`, `startDate`/`endDate`, `startTime`/`endTime`, `exceptDate`, `repeatCount`, `scheduleTimezone` (IANA name) | [Schedule](https://schema.org/Schedule) |
| **iCalendar RFC 5545** | `RRULE` needs `FREQ`. `UNTIL` and `COUNT` cannot both be used, and a rule with neither repeats forever. `RDATE` adds dates, `EXDATE` removes them (and wins over RRULE). A single changed occurrence gets an override component identified by `RECURRENCE-ID`, the occurrence's original start. `STATUS` is `TENTATIVE`, `CONFIRMED` or `CANCELLED`. | [RFC 5545 §3.3.10, §3.8.4.4, §3.8.5, §3.8.1.11](https://www.rfc-editor.org/rfc/rfc5545) |
| **EDTF (ISO 8601-2 profile)** | `2027-06` (month precision), `2027-06~` (approximate), `2027-06?` (uncertain), `2027-06/2027-11` (interval), `2027-XX` (unknown month), season codes 21–24, and hemisphere-specific seasons 29–32 at Level 2 | [LoC EDTF](https://www.loc.gov/standards/datetime/) |

**How each time shape fits:**

| Our shape | Best fit |
|---|---|
| One-off concert | schema.org `Event` with a `startDate`, or iCal `DTSTART` |
| Weekly Saturday market | iCal `RRULE:FREQ=WEEKLY;BYDAY=SA` plus `EXDATE`, or schema.org `Schedule` (`repeatFrequency=P1W`, `byDay`). Both have the same expressive power. |
| Run (81 shows, year-long exhibition) | **Expand to occurrences** (Google and PredictHQ both do this) under a parent event (`superEvent` / event-group). An exhibition is one event with `startDate`/`endDate`. |
| Festival with no announced dates | Nothing in schema.org or iCal. Use EDTF `2027-03~` or `2027-XX`, or PredictHQ's approach: a provisional date plus `state=predicted` plus a confidence score. |
| Season (whale season, Jun–Nov) | EDTF interval per year, e.g. `2027-06/2027-11`. EDTF always needs a year, so a recurring range with no year is not covered **[unverified that any standard covers it]**. In practice, store `month_from`/`month_to`. |

---

## 3. Change tracking and "what changed"

| Platform | Mechanism |
|---|---|
| PredictHQ | Poll with `updated.gte`. Deletions stay visible as `state=deleted` with a reason and `duplicate_of_id`, so consumers can see them. `first_seen` records when the event was first found ([search-events](https://docs.predicthq.com/api/events/search-events)). No webhooks found **[unverified]**. |
| Viator | `modified-since` endpoints with cursors ([guide](https://partnerresources.viator.com/travel-commerce/managing-product-availability-data/)) |
| Eventbrite | Webhooks send an `api_url`, which the consumer re-fetches ([webhooks](https://www.eventbrite.co/platform/docs/webhooks)) |
| Ticketmaster | Hourly full files that consumers compare themselves ([FAQ](https://developer.ticketmaster.com/support/faq/)) |
| iCalendar | `SEQUENCE`, `LAST-MODIFIED` and `DTSTAMP` per component ([RFC 5545 §3.8.7](https://www.rfc-editor.org/rfc/rfc5545)) |
| Google | Keep `startDate` stable, set `previousStartDate`, resubmit the sitemap ([Google](https://developers.google.com/search/docs/appearance/structured-data/event)) |

Nobody returns a field-level diff ("start moved from X to Y") except Google/schema.org through `previousStartDate`. Consumers are expected to compare snapshots themselves. A planner who looks again six months later needs a diff, so we would have to build one.

---

## 4. What to borrow, what to avoid (v1)

1. **Borrow PredictHQ's split between a series and its occurrences.** Store a parent `event` (one per show, market or festival) and child `occurrence` rows that already hold dates. Queries like "what's on 3–10 March" become a simple range query in SQLite. Keep the RRULE string on the parent only as provenance. Do not expand rules at query time.
2. **Borrow the date-confidence idea, but keep it simple.** Give each occurrence `date_precision` (`exact` | `day` | `month` | `season`) and `status` (`confirmed` | `provisional`), so it can be shown as "Hermanus Whale Festival — usually late Sept, dates TBA". This combines PredictHQ's `predicted` state with Ticketmaster's TBA flags.
3. **Model seasons as month ranges** (`month_from`, `month_to`, wrapping across the year allowed). Do not use EDTF strings in v1. We have only one season shape, and an EDTF parser would be overkill. Mention EDTF as a future export format.
4. **Never hard-delete.** Copy PredictHQ: keep `status` (`cancelled` / `postponed` / `duplicate`), `duplicate_of_id`, and `first_seen` / `updated` timestamps. Copy Google: keep the original `start` and add `previous_start` when an event is rescheduled.
5. **Offer change tracking through an `updated_since` query parameter**, like PredictHQ's `updated.gte` and Viator's `modified-since`, backed by an append-only `occurrence_history` (or `change_log`) table. That lets a trip view say "changed since you last looked". Skip webhooks in v1.
6. **Use schema.org `EventStatusType` names** for status values, so the data can later be published as Google-friendly markup at no extra cost.
7. **Avoid** PHQ-style predicted attendance and ML ranks. They need large data volumes. A hand-set `significance` (1–3) per event is enough for one town.
8. **Avoid** relying on Eventbrite, Ticketmaster or Songkick as the main data source for Hermanus. Eventbrite search is closed, and the others focus on music and big venues. Plan for curated or manual entry plus scraping local listings **[coverage claim unverified]**.
