"""Deterministic write checks: fetch the page, confirm the quote is on it, validate dates,
and check robots.txt. Agents propose; this code decides."""
import hashlib
import html
import io
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from pypdf import PdfReader

USER_AGENT = "MagicEventFeeder/0.1 (homework prototype)"
# Our agents run as Claude; honour opt-outs aimed at any of these.
AGENT_TOKENS = ("ClaudeBot", "anthropic-ai", "Claude-User", "MagicEventFeeder")

# organiser > official/municipal > venue > ticketing > media > aggregator
PRECEDENCE = {"organiser": 6, "official": 5, "venue": 4, "ticketing": 3, "media": 2, "aggregator": 1}

_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                            "‒": "-", "−": "-", " ": " ", " ": " ", " ": " "})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE)
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_on_page(quote: str, page_text: str) -> bool:
    q = normalize(quote)
    return len(q) >= 8 and q in normalize(page_text)


def quote_context(quote: str, page_text: str, chars: int = 200) -> str | None:
    """The normalised page text around a quote, so a reviewer can see what the quote refers to."""
    q, t = normalize(quote), normalize(page_text)
    i = t.find(q)
    if i < 0 or not q:
        return None
    return t[max(0, i - chars): i + len(q) + chars]


def html_to_text(raw: str) -> str:
    # keep JSON-LD (structured event data is a legitimate thing to quote), drop other scripts/styles
    raw = re.sub(r"(?is)<script(?![^>]*application/ld\+json)[^>]*>.*?</script>", " ", raw)
    raw = re.sub(r"(?is)<(style|noscript|template)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>|</(p|div|li|tr|h[1-6])>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return html.unescape(raw)


@dataclass
class Page:
    url: str
    text: str
    content_hash: str


class PageFetcher:
    """Fetches page text with a short in-memory cache, so one run reads each page once."""

    def __init__(self, ttl_seconds: int = 600):
        self.ttl = ttl_seconds
        self._cache: dict[str, tuple[float, Page]] = {}

    def fetch(self, url: str, fresh: bool = False) -> Page:
        hit = self._cache.get(url)
        if hit and not fresh and time.monotonic() - hit[0] < self.ttl:
            return hit[1]
        r = httpx.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=30)
        r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        if "pdf" in ctype or url.lower().endswith(".pdf"):
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages)
        else:
            text = html_to_text(r.text)
        page = Page(url, text, hashlib.sha256(normalize(text).encode()).hexdigest())
        self._cache[url] = (time.monotonic(), page)
        return page


def robots_allows(url: str) -> tuple[bool, str]:
    """(allowed, robots_url). Unreachable robots.txt counts as allowed, per the convention."""
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        r = httpx.get(robots_url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=15)
    except httpx.HTTPError:
        return True, robots_url
    if r.status_code >= 400:
        return True, robots_url
    parser = RobotFileParser()
    parser.parse(r.text.splitlines())
    return all(parser.can_fetch(token, url) for token in AGENT_TOKENS), robots_url


def validate_dates(start: str, end: str, today: date) -> str | None:
    """Return a rejection reason, or None if the dates are usable."""
    try:
        s, e = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        return "date_invalid"
    if s > e:
        return "date_invalid"
    if not (today.year - 1 <= s.year <= today.year + 3 and e.year <= today.year + 3):
        return "year_out_of_range"
    if e < today:
        return "date_in_past"
    return None
