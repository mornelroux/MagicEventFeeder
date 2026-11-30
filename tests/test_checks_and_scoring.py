from datetime import date

from app.checks import html_to_text, normalize, quote_on_page, validate_dates
from app.scoring import band, event_confidence, score_source

TODAY = date(2026, 11, 30)


# --- quote check: the guard against invented events -------------------------------------------

def test_quote_found_despite_whitespace_quotes_and_dashes():
    page = html_to_text("<p>FynArts Festival:&nbsp; 24 June 2027 &ndash; 4 July 2027</p><script>var x='24 June'</script>")
    assert quote_on_page("FynArts Festival: 24 June 2027 - 4 July 2027", page)


def test_invented_quote_is_rejected():
    page = html_to_text("<p>FynArts Festival: 24 June 2027 – 4 July 2027</p>")
    assert not quote_on_page("FynArts Festival: 20 June 2027 – 4 July 2027", page)


def test_tiny_quote_is_rejected():
    assert not quote_on_page("2027", "FynArts 2027")


def test_scripts_are_not_quotable_but_json_ld_is():
    raw = ('<script>var hidden = "Secret Gala 1 May 2027";</script>'
           '<script type="application/ld+json">{"name":"Whale Festival Family Walk","startDate":"2026-10-04T05:00:00Z"}</script>')
    text = html_to_text(raw)
    assert not quote_on_page("Secret Gala 1 May 2027", text)
    assert quote_on_page('"startDate":"2026-10-04T05:00:00Z"', text)


def test_normalize_curly_quotes():
    assert normalize("“every Saturday”") == '"every saturday"'


# --- dates -----------------------------------------------------------------------------------

def test_dates():
    assert validate_dates("2027-06-24", "2027-07-04", TODAY) is None
    assert validate_dates("2027-07-04", "2027-06-24", TODAY) == "date_invalid"
    assert validate_dates("2027-02-30", "2027-03-01", TODAY) == "date_invalid"
    assert validate_dates("2031-01-01", "2031-01-02", TODAY) == "year_out_of_range"
    assert validate_dates("2026-10-02", "2026-10-04", TODAY) == "date_in_past"


# --- scoring (weights from docs/02 §5) -----------------------------------------------------

def test_organiser_with_full_evidence_scores_very_likely():
    evidence = {"freshness": {"upcoming_count": 3}, "corroboration": [{}, {}]}
    score, b = score_source("organiser", evidence, {"accepted": 9, "rejected": 1}, verified=False)
    assert (b["authority"], b["freshness"], b["corroboration"], b["extraction"]) == (40, 20, 18, 14)
    assert score == 92 and band(score) == "Very likely"


def test_aggregator_scores_unlikely_until_a_planner_verifies_it():
    evidence = {"freshness": {"upcoming_count": 1}, "corroboration": []}
    score, _ = score_source("aggregator", evidence, {}, verified=False)
    assert score == 5 + 14 + 0 + 8 and band(score) == "Unlikely"
    verified, b = score_source("aggregator", evidence, {}, verified=True)
    assert verified == 80 and b["raised_by_verification_from"] == 27


def test_event_confidence_agreement_and_conflict():
    assert event_confidence([(90, "https://hermanuscountrymarket.co.za")], False) == 90
    two = [(90, "https://hermanuscountrymarket.co.za"), (34, "https://allevents.in/hermanus")]
    assert event_confidence(two, False) == 100
    assert event_confidence(two, True) == 70  # conflict: no agreement bonus, -20
    # two pages on the same site are not independent
    assert event_confidence([(70, "https://www.x.co.za/a"), (60, "https://x.co.za/b")], False) == 70
    assert event_confidence([], False) == 0
