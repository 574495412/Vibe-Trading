"""Post-hoc evidence join must preserve unresolved and unique keys."""

import copy

import pytest

from research.high_quality_factors.layline_hf_cmu_intersection import join


def data():
    pairs = [{"signal_date": "2005-01-31", "source_label": "A-200701", "candidate": "A",
              "category": "ONE_ISSUER_OBSERVED", "issuer_ciks": ["0000000001"],
              "unique_uncertain_filings": 2},
             {"signal_date": "2005-01-31", "source_label": "B-200701", "candidate": "B",
              "category": "NONE", "issuer_ciks": [], "unique_uncertain_filings": 0}]
    issuer = {"status": "POST_HOC_SAME_DAY_CHANGE_ISSUER_OBSERVATIONS_NOT_ADMITTED", "pairs": pairs,
              "by_category": {"ONE_ISSUER_OBSERVED": {"pairs": 1}, "NONE": {"pairs": 1},
                              "MULTIPLE_ISSUERS_OBSERVED": {"pairs": 0}}}
    price = {"status": "NOT_ADMITTED", "overall": {"candidate_pairs": 2, "agree": 1,
                                                     "cmu_file_missing": 1, "disagree": 0}}
    detail = [{"signal_date": p["signal_date"], "source_label": p["source_label"],
               "candidate": p["candidate"], "next_session": "2005-02-01",
               "status": "agree" if p["candidate"] == "A" else "cmu_file_missing"} for p in pairs]
    return issuer, price, detail


def test_join_retains_uncertain_issuer_and_missing_price():
    issuer, price, detail = data()
    result = join(issuer, price, detail, expected_pairs=2)
    assert result["table"] == {"NONE": {"cmu_file_missing": 1},
                               "one_with_excluded_rows_under_relaxed_rule": {"agree": 1}}


def test_duplicate_unmatched_and_false_marginals_fail_closed():
    issuer, price, detail = data()
    duplicate = [detail[0], copy.deepcopy(detail[0])]
    with pytest.raises(ValueError, match="duplicated or unmatched"):
        join(issuer, price, duplicate, expected_pairs=2)
    wrong = copy.deepcopy(detail); wrong[0]["candidate"] = "B"
    with pytest.raises(ValueError, match="duplicated or unmatched"):
        join(issuer, price, wrong, expected_pairs=2)
    price["overall"]["agree"] = 2
    with pytest.raises(ValueError, match="price marginal"):
        join(issuer, price, detail, expected_pairs=2)
