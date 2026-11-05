"""A same-day-change sensitivity never repairs another uncertainty."""

from research.high_quality_factors.layline_2005_same_day_sensitivity import group_observations, same_day_only
from research.high_quality_factors.layline_2005_issuer_audit import classify


def group(**changes):
    v = {"ticker": "ABC", "filing_date": "2005-01-04", "issuer_cik": "0000000100",
         "date_change_raw": "20050104", "url": "https://www.sec.gov/example", "filer_cik_raw": "100"}
    v.update(changes)
    return {"accession": "0000000000-05-000001", "uncertainty_reasons": ["filing_date_changed"],
            "versions": [v]}


def test_only_exact_same_day_and_only_reason_are_included():
    assert same_day_only(group())
    assert not same_day_only(group(date_change_raw="20050105"))
    assert not same_day_only(group(date_change_raw=""))
    g = group(); g["uncertainty_reasons"].append("url_filer_mismatch")
    assert not same_day_only(g)
    g = group(); g["versions"].append({**g["versions"][0], "date_change_raw": "20050105"})
    assert not same_day_only(g)


def test_same_day_sensitivity_still_excludes_signal_day():
    g = group()
    obs = group_observations(g, True)
    assert obs[0]["basis"] == "same_day_change_posthoc" and obs[0]["uncertainty_reasons"] == []
    pairs = [{"signal_date": "2005-01-04", "source_label": "ABC-201001", "candidate": "ABC"}]
    assert classify(pairs, obs)[0]["category"] == "NONE"
    pairs[0]["signal_date"] = "2005-01-05"
    assert classify(pairs, obs)[0]["category"] == "ONE_ISSUER_OBSERVED"
