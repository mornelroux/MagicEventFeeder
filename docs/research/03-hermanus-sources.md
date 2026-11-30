# 03 — Event sources for Hermanus & the Cape Whale Coast

Surveyed 2026-11-30. Each claim has a URL next to it. "Checked" means fetched directly (HTML, robots.txt, JSON-LD probe, or PDF text). "Search only" means the claim comes from search-result snippets and the page itself was not fetched.

## 1. Candidate sources

| # | Source | Covers | Date format / parseability | Currency | robots / terms | Trust |
|---|---|---|---|---|---|---|
| 1 | **Cape Whale Coast / Overstrand Tourism** – https://whalecoast.info/events-calendar/ | Whole Overstrand (Rooi-Els to Pearly Beach) | The page itself has almost no events: the weekly diary is a **PNG image** (`Tourism-Diary-25-29-Nov-2026-scaled.png`) and the monthly listing is a **PDF** table (Event / Dates / Time / Venue / Town). PDFs are listable via the WordPress media API: `https://whalecoast.info/wp-json/wp/v2/media?search=events&mime_type=application/pdf`. The Events Calendar (tribe) REST route is disabled (404). | PDFs refreshed weekly (latest dated 2026-11-26) | `Disallow:` empty, so all paths allowed | **High** (municipal) |
| 2 | **Cape Whale Coast "Events 2026" annual sheet** – https://whalecoast.info/wp-content/uploads/2022/06/OM-Cape-Whale-Coast-Events-070826-1-1.pdf | Every annual festival, race and art route in the region for 2026, plus recurring notes | One-page PDF table. `pdftotext -layout` extracts it cleanly. | Issued Aug 2026 (an older 060326 version now returns 404) | as above | **High**. This is the best single seed source. |
| 3 | **Hermanus FynArts** (organiser) – https://www.hermanusfynarts.co.za | FynArts festival, FynArts Select, Sunset Concert | Wix site, free text ("20 \| 21 \| 22 \| NOVEMBER 2026"). No Event JSON-LD found. | Current, already lists 2027 dates | Allows `/`; sitemap.xml available | **High** |
| 4 | **Hermanus Whale Festival** (organiser) – https://hermanuswhalefestival.co.za | Whale Festival programme | Free text ("Taking place from 2–4 October 2026"). curl returns a **Mod_Security 406 error**; WebFetch works. | 2026 shown; nothing yet for 2027 | Bot filtering (WAF) | **High** |
| 5 | **Kalfiefees** (organiser) – https://kalfiefees-hermanus.co.za | Afrikaans arts festival, August | Not fetched | – | robots.txt **disallows ClaudeBot, GPTBot, anthropic-ai, CCBot, etc.** and sets `Content-Signal: ai-train=no`. **Do not scrape with an AI agent.** | High (organiser), but off-limits |
| 6 | **Hermanus Country Market** (organiser) – https://hermanuscountrymarket.co.za | Weekly market + holiday night markets | Prose ("every Saturday from 9am to 2pm"; "Friday Night Markets (17:00 – 21:00): 11 Dec, 18 Dec, 1 Jan & 8 Jan") | Current (Dec 2026/Jan 2027 shown) | Not checked | **High** |
| 7 | **Quicket** – https://www.quicket.co.za/events/?search=hermanus | Ticketed events: festivals, wine, runs | Each event page has **schema.org `Event` JSON-LD** (`startDate` in **UTC**: e.g. `2026-10-04T05:00:00Z` = 07:00 SAST). The search page lists 44 "2026" and 11 "2027" mentions. | Live | Blocks a list of named SEO bots; `*` was not checked in full | **Med-high** (organisers post their own listings) |
| 8 | **Howler** – https://www.howler.co.za | Mostly music/festival ticketing | Search is JS-rendered; very few Hermanus hits | – | robots.txt returns 404 | Low coverage |
| 9 | **Webtickets** – https://www.webtickets.co.za | Theatre/events | Search returned almost nothing for Hermanus | – | Only disallows `/eventmanager/` | Low coverage |
| 10 | **Computicket** – https://www.computicket.com | National ticketing | Not assessed (robots.txt redirects with a 301) | – | – | Unknown |
| 11 | **Wesgro** (provincial tourism) – https://www.wesgro.co.za/travel/events/ | Western Cape events | Search snippets show date ranges ("5 - 10 Aug 2026"), but **the two Hermanus event URLs I checked return 404** | Links go stale | Disallows `/craft/` only | Med |
| 12 | **Xplorio Hermanus/Gansbaai** – https://xplorio.com/hermanus/en/things-to-do/events | Local directory + news blog | HTML list, no JSON-LD | Active (51 "2026" mentions) | Permissive | Med |
| 13 | **Overstrand Municipality** – https://www.overstrand.gov.za/top-things-to-do-this-weekend/ | Weekly "things to do" post | HTML/WordPress post; mirrors the whalecoast diary | Weekly | Standard WP exclusions | High, but a duplicate of #1 |
| 14 | **allevents.in** – https://allevents.in/hermanus/all | Aggregates Facebook and ticketing events | HTML + JSON-LD (breadcrumbs only seen); lots of 2027 mentions | Live | `ClaudeBot Crawl-delay: 10` | **Low** (auto-scraped, duplicates) |
| 15 | **sa-venues / capetownmagazine / whatsonincapetown** | Aggregators | HTML prose | Often stale (sa-venues still said FynArts 2026 was "TBC"; search only) | – | Low |
| 16 | **Facebook Events** | Markets, wine estates, restaurants | Requires a login | – | Meta terms prohibit automated collection | Med content, unusable for automation |
| 17 | **Organiser micro-sites**: Lighthouse2Lighthouse (https://www.lighthouse2lighthouse.co.za), Hangklip Marathon (https://www.hangklipmarathon.co.za), Stanford in Bloom (https://stanfordinbloom.co.za) | Single events | Prose and countdown widgets | Mixed | – | High |
| 18 | **Blocked organiser sites**: Fernkloof (https://www.fernkloof.org.za), Wines2Whales (https://www.wines2whales.com), Epic Series (https://www.epic-series.com) | Flower show, MTB stage race | **406/403 to curl**; unparsed | – | WAF | High content, hard access |

## 2. Seed list (golden test set candidates)

Status key: **V-org** = confirmed on the organiser's site. **V-muni** = confirmed in the municipal 2026 sheet (source #2, "ANN") or the Nov 2026 PDF (https://whalecoast.info/wp-content/uploads/2022/06/Tourism-November-Events-251126.pdf, "NOV"). **UNVERIFIED** = no first-hand source was fetched.

| # | Event | Type | Usual timing | Latest confirmed dates | Source | Status |
|---|---|---|---|---|---|---|
| 1 | Hermanus FynArts Festival | recurring (annual, 9–10 days) | June | 6–14 Jun 2026; **next: 24 Jun – 4 Jul 2027** | ANN; https://www.hermanusfynarts.co.za | V-muni + V-org |
| 2 | FynArts Select: Masters and Makers | recurring? (2026 edition) | November | 20–22 Nov 2026 | https://www.hermanusfynarts.co.za | V-org |
| 3 | FynArts Old Harbour Sunset Concert | single | March | 6 Mar 2027 | https://www.hermanusfynarts.co.za | V-org |
| 4 | Hermanus Whale Festival | recurring (annual weekend) | late Sep / early Oct | 2–4 Oct 2026 | https://hermanuswhalefestival.co.za; ANN | V-org + V-muni |
| 5 | Whale Festival Family Walk | run | Sunday of festival weekend | 4 Oct 2026, 07:00 SAST | https://www.quicket.co.za/events/395154-hermanus-whale-festival-family-walk-2026/ | V (ticketing JSON-LD) |
| 6 | Southern right whale season | season | "June till November" | ongoing annually | https://whalecoast.info (site tagline) | V-muni (as a range only; peak months not confirmed first-hand) |
| 7 | Hermanus Country Market | recurring weekly | Every Saturday 09:00–14:00, Hermanus Cricket Club | year-round | https://hermanuscountrymarket.co.za | V-org |
| 8 | Country Market holiday night markets | recurring (seasonal) | Dec/Jan Fridays (+ Wednesdays) 17:00–21:00 | 11 Dec, 18 Dec 2026, 1 Jan, 8 Jan 2027 | https://hermanuscountrymarket.co.za | V-org |
| 9 | Hermanus Art in the Park | recurring monthly | 1st Sunday of the month, Country Market venue | – | ANN | V-muni |
| 10 | Hermanus First Friday Artwalk | recurring monthly | 1st Friday of the month | – | ANN | V-muni. A claimed **June–Aug winter break is UNVERIFIED** (aggregator snippets only). |
| 11 | Kalfiefees (Hermanus Kunstefees) | recurring (annual) | early August | 5–10 Aug 2026 (Onrus & Hermanus) | ANN | V-muni. Organiser site is blocked to AI agents; sa-venues gives "1–10 Aug" (search only). |
| 12 | Stanford in Bloom | recurring (annual) | mid–late Sept | 12–27 Sep 2026 | ANN; https://stanfordinbloom.co.za (2026 edition confirmed) | V-muni |
| 13 | Fernkloof Flower Show | recurring (annual) | last weekend of Sept | 25–27 Sep 2026 | ANN | V-muni (organiser site 406) |
| 14 | Stanford Wine & Cheese Festival (Walker Bay Estate) | single/annual? | early Oct | 3 Oct 2026 | ANN | V-muni |
| 15 | Pam Golding Hangklip Marathon (Kleinmond) | run (inaugural 2026) | October | Sun 25 Oct 2026 | https://www.hangklipmarathon.co.za; ANN | V-org |
| 16 | FNB Wines2Whales (MTB, finishes Benguela Cove, Hermanus) | run (multi-race series) | November | 6–15 Nov 2026 | ANN | V-muni. Wesgro reportedly says 5 vs 6 Nov (search only). |
| 17 | Kleinmond Inniebos Kunstefees (KliK) | recurring | late Nov | 27–29 Nov 2026 | ANN; NOV | V-muni |
| 18 | Lighthouse2Lighthouse Walk (to Danger Point) | run (multi-day) | March | 5–8 Mar 2026; **official walk 11 Mar 2027** | ANN; https://www.lighthouse2lighthouse.co.za | V-muni + V-org |
| 19 | Baardskeerdersbos Art Route | recurring | late March | 27–29 Mar 2026 | ANN | V-muni |
| 20 | Race2Hermanus Triathlon | run | early May | 3 May 2026 | ANN | V-muni |
| 21 | Stanford River Race | run | May | 9 May 2026 | ANN | V-muni |
| 22 | Stanford 100 Miler | run | early Dec | 5 Dec 2026 | ANN | V-muni |
| 23 | Hawston Sea Festival | recurring | early Dec | 5 Dec 2026 | ANN | V-muni |
| 24 | Gansbaai Christmas Lights Festival | recurring | "Dec" (day not given) | Dec 2026 | ANN | V-muni (month only) |
| 25 | Trans Agulhas Boat Race (Gansbaai) | recurring | 31 Dec | 31 Dec 2026 | ANN | V-muni |
| 26 | parkrun (Hemel-en-Aarde, Benguela Cove, Harold Porter Betty's Bay, Groeneweide Gansbaai) | recurring weekly | Every Saturday 08:00 | – | ANN | V-muni |
| 27 | Kleinmond Ceramic Festival | recurring | "Oct" (day not given) | Oct 2026 | ANN | V-muni (month only) |
| 28 | Hemel-en-Aarde Pinot Noir (& Chardonnay) Celebration | recurring? | historically late January | none confirmed for 2026/2027 | (search snippets only, e.g. Quicket 287384) | **UNVERIFIED** |

Excluded on purpose: a generic "Hermanus Wine & Food Festival" (no evidence found) and one-off pub quizzes.

## 3. Observations for design

**How dates are written**
- Exact ranges: "6 - 14 June", "27 Nov - 1 Dec". The year usually comes only from the document header ("EVENTS 2026").
- Month only: "Dec", "Oct". This is a precision of *month*, so the model needs `date_precision` (day / month / season / TBC).
- Rules instead of dates: "1st Friday of the month", "every Saturday at 8:00", "Every Saturday throughout December and January". Store these as RRULEs and expand them, not as instances.
- Lists of separate days: "11 Dec, 18 Dec, 1 Jan & 8 Jan" (spans a year boundary); "28 & 29".
- Seasons: "Whale watching June till November". This is a season entity, not an event.
- Times: Quicket JSON-LD uses UTC (`05:00Z`) for a 07:00 SAST start. Normalise to `Africa/Johannesburg`.
- Stale placeholders: aggregators still showed "2026 dates TBC" after the event had happened. A countdown on the Hangklip page showed "182 days" (static cached render).

**Duplication and conflicts**
- The same event appears on the organiser site, the municipal PDF, Wesgro, Quicket, Xplorio, sa-venues and allevents. Expect 3–6 copies per festival, with different titles ("Kalfiefees" / "Hermanus Times Kalfiefees" / "Hermanus Kunstefees").
- Real conflicts found:
  - Kalfiefees: 5–10 vs 1–10 Aug.
  - Wines2Whales: 5 vs 6 Nov.
  - Country Market hours: organiser says 09:00–14:00; aggregators say 08:00–12:00 or 08:00–13:00. Founding year: organiser says 2007, aggregators say 2006.
  - FynArts exhibition: 5 vs 6 Jun.
- Use a source-precedence rule (organiser > municipal > ticketing > aggregator) and keep the provenance of each field.
- The municipal sheet links `www.kalfiefees.co.za`, but the real domain is `kalfiefees-hermanus.co.za`. Even trusted sources carry wrong URLs.

**Gaps**
- Wine estate events (Hemel-en-Aarde, Stanford) mostly live on Facebook, Quicket and estate blogs. No consolidated feed was found.
- Next-year dates are sparse. As of 30 Nov 2026 only FynArts (Jun–Jul 2027), the Sunset Concert (Mar 2027) and L2L (Mar 2027) have published 2027 dates. For 6–18-month planning the feed must **project** recurring events ("usually early Oct") with an explicit "projected / unconfirmed" status.
- Whale season peak months could not be confirmed from a first-party source (only "June till November").

**What a scraper or agent will struggle with**
- The best regional data is locked in PDFs and a weekly PNG. This needs PDF table extraction, and OCR for the diary.
- WAF/bot blocks: whale festival (Mod_Security 406), Fernkloof (406), Wines2Whales/Epic (403).
- An explicit AI opt-out: Kalfiefees blocks ClaudeBot/GPTBot. The design needs a per-source allow/deny policy and a manual-entry or partner-feed path.
- JS-rendered sites (Wix FynArts, Howler) and image-only programmes.
- Dead links on aggregators (Wesgro 404s, removed municipal PDF versions). URLs should not be treated as stable IDs.
- Year inference from headers, and lists that cross the Dec→Jan boundary.
- Afrikaans and English mixed in titles and venues ("NG Kerksaal, 1ste laan", "Kunstefees").
