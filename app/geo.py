"""Distance and geocoding. Coordinates always come from here, never from an LLM."""
import json
import math
import threading
import time
from pathlib import Path

import httpx

EARTH_RADIUS_KM = 6371.0
CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "geocode_cache.json"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "MagicEventFeeder/0.1 (homework prototype)"

_cache_lock = threading.Lock()
_last_call = [0.0]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def circle_contains(outer_lat, outer_lng, outer_r, inner_lat, inner_lng, inner_r) -> bool:
    return haversine_km(outer_lat, outer_lng, inner_lat, inner_lng) + inner_r <= outer_r


def _load_cache() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text())
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=1, sort_keys=True))


def _nominatim(query: str) -> tuple[float, float] | None:
    # Nominatim usage policy: at most 1 request per second, identify the client.
    wait = 1.1 - (time.monotonic() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.monotonic()
    r = httpx.get(NOMINATIM_URL, params={"q": query, "format": "json", "limit": 1, "countrycodes": "za,na,bw,zw,mz,sz,ls"},
                  headers={"User-Agent": USER_AGENT}, timeout=15)
    r.raise_for_status()
    hits = r.json()
    return (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else None


def geocode(venue: str | None, town: str | None) -> tuple[float, float, str] | None:
    """Return (lat, lng, precision) for a venue, falling back to its town. Cached on disk."""
    queries = []
    if venue and town:
        queries.append(("venue", f"{venue}, {town}"))
    if town:
        queries.append(("town", town))
    elif venue:
        queries.append(("venue", venue))
    with _cache_lock:
        cache = _load_cache()
        for precision, q in queries:
            key = q.strip().lower()
            if key in cache:
                hit = cache[key]
                if hit:
                    return hit[0], hit[1], precision
                continue
            try:
                hit = _nominatim(q)
            except httpx.HTTPError:
                return None  # transient: don't cache a failure
            cache[key] = list(hit) if hit else None
            _save_cache(cache)
            if hit:
                return hit[0], hit[1], precision
    return None
