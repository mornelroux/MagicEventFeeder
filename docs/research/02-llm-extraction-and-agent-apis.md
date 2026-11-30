# 02 — LLM extraction and agent-friendly APIs (state of the art, late 2026)

All pricing pages were fetched on **2026-11-30**. Prices change, so re-check them before quoting. Items marked **[unverified]** were not confirmed on a primary source.

## 1. Search and fetch tooling for agents

| Tool | What it does | Pricing model (source) | Fit for ~10 sources weekly |
|---|---|---|---|
| **Claude web search (server tool)** | Anthropic runs the search inside a Messages API call. Results count as input tokens. | $10 per 1,000 searches plus tokens ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)) | Good for *discovery* of new sources. Not needed for known URLs. |
| **Claude web fetch (server tool)** | Fetches HTML/PDF into context. Has `max_uses`, `allowed_domains`, `max_content_tokens`, optional citations and `use_cache:false`. **No JS rendering.** Can only fetch URLs already present in the conversation ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool)). | No fee beyond tokens. Docs estimate ~2,500 tokens for an average 10 kB page ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)). | Fine, but results may come from Anthropic's cache. You also can't hash or diff the raw page in your own code before paying for tokens. |
| **Exa** | Neural search, plus `/contents` for page text | Search $4–7 per 1k requests; contents $1 per 1k pages per content type; $10/month free credit ([pricing](https://exa.ai/pricing)) | Cheap discovery. Overkill for fixed URLs. |
| **Tavily** | Search, extract, map and crawl built for agents | $0.008/credit pay-as-you-go; 1,000 free credits/month ([pricing](https://www.tavily.com/pricing)). Search costs 1–2 credits; extract costs 1 credit per 5 URLs ([credits](https://docs.tavily.com/documentation/api-credits)). | Fits inside the free tier at this volume. |
| **Firecrawl** | Scrape/crawl to markdown, JS rendering, JSON extraction, **change tracking** | 1 credit/page; JSON format +4 credits/page; free plan 1,000 credits/month; Hobby $19 for 5k ([pricing](https://www.firecrawl.dev/pricing)) | Strong fallback for JS-heavy pages. Its built-in diffing is useful. |
| **Jina Reader** | Put `r.jina.ai/` in front of a URL to get clean LLM-ready text | Free without a key at 20 RPM; with a key you pay per output token, and new keys get 10M free tokens ([reader](https://jina.ai/reader/)). Paid per-token price not shown on the page. | Zero-cost markdown conversion for a v1. |
| **Perplexity** | Search API returns ranked results; Sonar/Agent API returns grounded answers | Search API $5 per 1k requests ($1 for fast mode) ([pricing](https://docs.perplexity.ai/getting-started/pricing)). Sonar token and request fees **[unverified]**: secondary sources disagree. | Answer engines hide the evidence. Avoid them for the verification step. |
| **httpx + trafilatura/readability** | Plain HTTP GET plus main-text extraction. Trafilatura uses readability and jusText as fallbacks and extracts dates and metadata ([docs](https://trafilatura.readthedocs.io/en/latest/)). | Free | **Best default** for known sources. You keep the raw bytes, which lets you hash them and send conditional GETs. |

## 2. Structured extraction with LLMs

**Mechanisms.** Claude structured outputs (`output_config.format` with a JSON schema, or `strict: true` tools) use constrained decoding, so responses always parse and match the schema. The docs say directly that **schema compliance ≠ semantic correctness** ([docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)). Unsupported schema features include numeric min/max, string length limits and `oneOf`, so enforce those in Pydantic afterwards ([docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)).

**Free structured data first.** Many event pages embed schema.org `Event` JSON-LD with `startDate`, `endDate`, `eventStatus` (`EventCancelled`, `EventRescheduled`…) and `previousStartDate` ([schema.org](https://schema.org/Event)). Parse that deterministically before calling any LLM.

**Failure modes for events**
- *Year inference:* "Sat 14 March" with no year, so the model guesses. Normalising time expressions is still hard. A 2025 paper reports state-of-the-art accuracy/F1 around 0.62 on end-to-end time normalisation ([arXiv 2507.06450](https://arxiv.org/abs/2507.06450)). LLMs do better when given wider discourse context ([arXiv 2404.07775](https://arxiv.org/abs/2404.07775)).
- *DD/MM vs MM/DD:* South African sites usually write DD/MM, but US-built platforms may not **[unverified heuristic]**.
- *Timezone:* local times should be stored as `Africa/Johannesburg` (SAST, UTC+2).
- *Invented or merged events* from navigation menus, archives or "past events" sections. How the page is represented changes hallucination rates in LLM web-record extraction ([NEXT-EVAL, arXiv 2505.17125](https://arxiv.org/abs/2505.17125)).

**Mitigations (in order of value)**
1. **Verbatim evidence quotes.** The schema requires `evidence_quote` for the title and the date. Code then checks that each quote is a substring of the normalised page text, and rejects the record if not. SafePassage does the same thing (extract plus context, then a string aligner, then a scorer) and reports up to 85% fewer hallucinations ([arXiv 2510.00276](https://arxiv.org/abs/2510.00276)).
2. **Deterministic validators:** date parses; date falls within [today − 1 day, today + 18 months]; weekday in the quote matches the computed date; the place is Hermanus or within N km. Pass `retrieved_at` and the page's publish date as the year anchor.
3. **Small model extracts, bigger model reviews** only records that are new, changed or low-confidence. Haiku-class models are about 20× cheaper per token than Sonnet-class ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
4. Keep `confidence` and `needs_review`. Never auto-publish a record that failed validation.

## 3. Change detection (don't pay twice)

- **HTTP conditional GET:** store `ETag` and `Last-Modified`, then send `If-None-Match` / `If-Modified-Since`. A `304` returns no body ([MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Conditional_requests)). Many CMSs don't send validators, so treat this as a bonus, not the main check.
- **Content hash of the *extracted main text*,** not the raw HTML, so that ads, CSRF tokens and footer dates don't trigger re-extraction. If the hash is unchanged, skip the LLM and mark existing events as "seen".
- **Record-level diff:** compare the new extraction with stored records by `event_key` and emit `added`, `updated` (with field-level before/after), `removed_from_source` and `cancelled`. Don't delete on the first absence. Require two consecutive misses, because pages fail transiently.
- Firecrawl's `changeTracking` (`new`/`same`/`changed`/`removed`, with git-diff or JSON diff) is a managed alternative. It costs nothing extra beyond scrape credits, except JSON mode at 5 credits ([docs](https://docs.firecrawl.dev/features/change-tracking)).
- Claude web fetch caches by default. Set `use_cache:false` when freshness matters ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool)).

## 4. Entity resolution / dedup

- **Blocking key:** `(start_date, normalised venue or town)`. Only compare candidates within the same block, optionally ±1 day.
- **Fuzzy title match** inside a block, e.g. RapidFuzz `token_set_ratio` ([RapidFuzz](https://github.com/rapidfuzz/RapidFuzz)). Treat ≥90 as the same event and <60 as different **[thresholds are a heuristic; tune on your data]**.
- **LLM judge only for the grey zone (60–90).** Ask for a yes/no answer plus a reason. Generative LLMs match entities close to fine-tuned models with few or no examples, and handle unseen entities better ([Peeters et al., EDBT 2025](https://arxiv.org/abs/2310.11244)).
- Keep every `source_observation`. The canonical event links to its observations, so provenance survives merges.

## 5. Agent-friendly API design

**MCP vs HTTP+OpenAPI.** MCP (spec revision 2026-07-28) is JSON-RPC with stateless requests. It exposes tools, resources and prompts, and supports pagination and caching utilities ([spec](https://modelcontextprotocol.io/specification/latest)). Most official MCP servers wrap REST APIs; one cited study puts it at 88.6% ([Nango, secondary](https://nango.dev/blog/mcp-vs-tool-calls-for-ai-agents)). **Recommendation:** build FastAPI first, since it generates OpenAPI and serves curl, Codex and humans. Then add a thin MCP wrapper of 3–5 tools if Claude Desktop or Claude Code users need it. **llms.txt** is an informal proposal from Sept 2024, not a standard: a markdown index at `/llms.txt` plus `.md` page versions ([llmstxt.org](https://llmstxt.org/)). It is cheap to add and helps agents discover the API.

**Concrete design rules** (from Anthropic's [Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents), Sept 2025, and [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), Dec 2024):
1. Expose **few, task-shaped endpoints** (`search_events`, `submit_observations`, `get_changes_since`), not CRUD on every table.
2. Return **human-readable fields** (venue name, ISO date with timezone) rather than opaque IDs only.
3. Add `response_format=concise|detailed`, pagination and filters, with sane default limits.
4. **Errors must say how to fix the request** and include a valid example.
5. Use **unambiguous parameter names** (`start_date_from`, `source_url`) and strict Pydantic models. Use poka-yoke design: absolute ISO dates only, no "next Saturday".
6. **Idempotent writes:** have the client send `Idempotency-Key`, or derive the key from `(source_url, content_hash)` ([IETF draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)). Re-submitting must never duplicate.
7. **Return reasons and evidence:** every event carries `sources[]` with `url`, `evidence_quote`, `retrieved_at` and `verification_status`. Every rejection carries `reason_code` and a message.
8. Keep `run_id` on writes so a run can be audited or rolled back.

## 6. Recommended stack for a simple v1

1. **Fetch:** httpx with conditional GET, then trafilatura to markdown. Use Jina Reader or Firecrawl only for JS-rendered sources.
2. **Discovery** (monthly, not weekly): Claude web search or Tavily free tier to propose new sources. A human approves the source list.
3. **Extract:** JSON-LD first. Otherwise one Haiku-class call per *changed* page with a strict JSON schema and required evidence quotes.
4. **Verify in plain code:** substring check, date/geo/weekday validators, Pydantic. Send only failures and new/changed records to a Sonnet-class reviewer.
5. **Store:** SQLite tables `sources`, `page_snapshots(hash, etag)`, `observations`, `events` and `event_changes`.
6. **Dedup:** blocking key, then RapidFuzz, then an LLM judge for the grey zone only.
7. **API:** FastAPI/OpenAPI with idempotent `POST /observations`, `GET /events` and `GET /changes?since=`. Add `/llms.txt`, plus an optional MCP wrapper.
8. Use the **Batch API (50% off)** for the extraction step, since a weekly job isn't latency-sensitive ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).

**Weekly cost formula**

`cost ≈ P_changed × (T_in × p_in + T_out × p_out) + R × (T_in_r × p_in_r + T_out_r × p_out_r) + S × p_search`

Prices from the [pricing page](https://platform.claude.com/docs/en/about-claude/pricing), fetched 2026-11-30, standard / batch:
- Claude Haiku 5.5 (prompts ≤100k tokens): $0.10 / $0.05 input, $0.50 / $0.25 output per MTok
- Claude Sonnet 5.5: $2 / $1 input, $10 / $5 output per MTok
- Web search: $0.01 each

**Assumptions:**
- 10 sources × 5 pages = 50 pages; 60% unchanged and skipped, so `P_changed` = 20
- `T_in` = 6k tokens (page plus prompt), `T_out` = 800
- `R` = 15 reviews at 3k in / 500 out
- `S` = 0 weekly searches

Models from 4.7 onward use a tokenizer that produces about 30% more tokens, which is already in the 6k assumption ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).

**Worked example:**
- Extraction (Haiku, standard): 20 × (6,000 × $0.10 + 800 × $0.50) / 1M ≈ **$0.02**
- Review (Sonnet, standard): 15 × (3,000 × $2 + 500 × $10) / 1M ≈ **$0.17**
- **Total ≈ $0.20/week.** A cold first run with nothing cached is about $0.25. Even 10× these assumptions stays under $3/week.

**Caveat:** if instead a *Claude agent* drives the whole crawl in a long agent loop, the conversation context re-reads every page on every turn. That can multiply input tokens 5–20× **[estimate, unverified]**. That is the argument for "LLM at the edges, plain code at the core".
