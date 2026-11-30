"""Source trust and event confidence. Code computes the scores from evidence; agents never score.
Weights are the defaults in docs/02-agent-pipeline-spec.md §5 (to be confirmed by the owner)."""
from urllib.parse import urlsplit

AUTHORITY = {"organiser": 40, "official": 36, "venue": 32, "ticketing": 28, "media": 15, "aggregator": 5}
VERIFIED_FLOOR = 80
AGREEMENT_BONUS = 10
CONFLICT_PENALTY = 20


def band(score: int) -> str:
    if score >= 80:
        return "Very likely"
    if score >= 60:
        return "Likely"
    if score >= 40:
        return "Uncertain"
    return "Unlikely"


def score_source(kind: str, evidence: dict, stats: dict, verified: bool) -> tuple[int, dict]:
    authority = AUTHORITY.get(kind, 0)

    fresh = evidence.get("freshness") or {}
    upcoming = int(fresh.get("upcoming_count") or 0)
    freshness = 20 if upcoming >= 3 else 14 if upcoming >= 1 else 0

    corroborated = len(evidence.get("corroboration") or [])
    corroboration = [0, 10, 18, 25][min(corroborated, 3)]

    accepted, rejected = int(stats.get("accepted", 0)), int(stats.get("rejected", 0))
    extraction = 8 if accepted + rejected == 0 else round(15 * accepted / (accepted + rejected))

    breakdown = {"authority": authority, "freshness": freshness, "corroboration": corroboration, "extraction": extraction,
                 "accepted": accepted, "rejected": rejected}
    score = authority + freshness + corroboration + extraction
    if verified and score < VERIFIED_FLOOR:
        breakdown["raised_by_verification_from"] = score
        score = VERIFIED_FLOOR
    return min(score, 100), breakdown


def domain(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def event_confidence(sources: list[tuple[int, str]], has_conflict: bool) -> int:
    """sources: (trust_score, url) for every source backing the event."""
    if not sources:
        return 0
    score = max(s for s, _ in sources)
    if has_conflict:
        score -= CONFLICT_PENALTY  # a source that contradicts the event is not agreeing with it
    elif len({domain(u) for _, u in sources}) >= 2:
        score += AGREEMENT_BONUS
    return max(0, min(100, score))
