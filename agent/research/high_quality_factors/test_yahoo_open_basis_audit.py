"""Synthetic boundary checks for the frozen source-basis experiment."""
import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.yahoo_open_basis_audit import pair_audit, positive


def make_pair(ticker="AAA", price=10.0, source="yahoo"):
    return pd.DataFrame([{"signal": pd.Timestamp("2005-01-31"),
        "next": pd.Timestamp("2005-02-01"), "ticker": ticker,
        "open": price, "source": source}])


def test_future_only_same_security_actions_reconstruct_historical_level():
    splits = pd.DataFrame([
        {"ticker": "AAA", "date": pd.Timestamp("2005-02-01"), "stock_splits": 7.0},
        {"ticker": "AAA", "date": pd.Timestamp("2005-03-01"), "stock_splits": 2.0},
        {"ticker": "AAA", "date": pd.Timestamp("2006-03-01"), "stock_splits": 4.0},
        {"ticker": "BBB", "date": pd.Timestamp("2006-03-01"), "stock_splits": 3.0},
    ])
    result = pair_audit(make_pair(), splits, {("AAA", "2005-02-01"): 80.0})
    d = result["years"]["2005"]["all"]
    assert d["yahoo_both_positive_candidate_available"] == 1
    assert d["raw_stored_agrees"] == 0
    assert d["candidate_agrees"] == 1
    assert d["changed_from_disagreement_to_agreement"] == 1


def test_missing_or_invalid_data_are_counted_not_spliced():
    pairs = pd.concat([make_pair(), make_pair("BBB", source="wiki"),
                       make_pair("CCC", price=np.nan), make_pair("DDD")], ignore_index=True)
    splits = pd.DataFrame([{"ticker": "AAA", "date": pd.Timestamp("2005-03-01"), "stock_splits": -2.0},
                           {"ticker": "BBB", "date": pd.Timestamp("2005-03-01"), "stock_splits": 2.0}])
    anchors = {("AAA", "2005-02-01"): 20.0, ("BBB", "2005-02-01"): 20.0,
               ("CCC", "2005-02-01"): 20.0}
    d = pair_audit(pairs, splits, anchors)["years"]["2005"]["all"]
    assert d["source_member_pairs"] == 4
    assert d["invalid_or_missing_open"] == 1
    assert d["missing_cmu_open"] == 1
    assert d["invalid_later_split"] == 1
    assert d["yahoo_both_positive_candidate_available"] == 0


def test_duplicate_action_records_cannot_inflate_split_factor():
    splits = pd.DataFrame([{"ticker": "AAA", "date": pd.Timestamp("2005-03-01"), "stock_splits": 2.0}] * 2)
    with pytest.raises(ValueError, match="duplicate"):
        pair_audit(make_pair(), splits, {("AAA", "2005-02-01"): 40.0})


def test_neutral_unit_factor_is_not_an_observed_split():
    splits = pd.DataFrame([{"ticker": "AAA", "date": pd.Timestamp("2005-03-01"), "stock_splits": 1.0}])
    result = pair_audit(make_pair(), splits, {("AAA", "2005-02-01"): 10.0})
    groups = result["years"]["2005"]
    assert groups["with_later_split"]["source_member_pairs"] == 0
    assert groups["without_observed_later_split"]["source_member_pairs"] == 1
    assert groups["all"]["candidate_agrees"] == 1


@pytest.mark.parametrize("bad", [True, False, np.bool_(True), 1+0j, np.complex128(0j)])
def test_boolean_or_complex_split_is_not_ignored_as_neutral(bad):
    splits = pd.DataFrame({"ticker": ["AAA"], "date": [pd.Timestamp("2005-03-01")],
                           "stock_splits": pd.Series([bad], dtype=object)})
    result = pair_audit(make_pair(), splits, {("AAA", "2005-02-01"): 10.0})
    assert result["years"]["2005"]["all"]["invalid_later_split"] == 1
    assert result["years"]["2005"]["all"]["yahoo_both_positive_candidate_available"] == 0


@pytest.mark.parametrize("bad", [True, np.bool_(True), 1+0j, np.complex128(1+3j), None, 0, -1, np.inf, np.nan])
def test_invalid_open_cannot_become_positive(bad):
    assert positive(bad) is None
