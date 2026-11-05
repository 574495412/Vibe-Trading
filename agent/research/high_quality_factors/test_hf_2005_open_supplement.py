import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.hf_2005_open_supplement import count_pairs, daily_category, minute_category


def test_price_classification_never_treats_invalid_values_as_positive():
    assert daily_category(None, False) == "absent_row"
    assert daily_category(None, True) == "missing_open"
    assert daily_category(float("inf"), True) == "nonfinite_open"
    assert daily_category(0.0, True) == "nonpositive_open"
    assert daily_category(np.bool_(True), True) == "invalid_type"
    assert daily_category(1 + 1j, True) == "invalid_type"
    assert minute_category([]) == "no_bar"
    assert minute_category([(100., 50.)]) == "unique_valid"
    assert minute_category([(100., 50.), (100., 50.)]) == "duplicate_bar"
    assert minute_category([(100., 0.)]) == "unique_invalid"


def test_all_members_retained_and_missing_shard_not_counted_as_absent_bar():
    active = ["A", "B", "C", "D"]
    daily = pd.DataFrame({"ticker": ["A", "B", "C"], "open": [100., np.nan, 0.],
                          "source": ["yahoo"] * 3})
    minute = pd.DataFrame({"ticker": ["A", "B", "C", "C"], "open": [100., 20., 9., 9.],
                           "volume": [5., 10., 7., 7.]})
    result = count_pairs(active, daily, minute, {"B"})
    labels = {x["ticker"]: x for x in result["source_labels"]}
    assert result["members"] == 4
    assert sum(r["count"] for r in result["cross_tab"]) == 4
    assert labels["A"]["daily_open_category"] == "positive_open"
    assert labels["B"]["daily_open_category"] == "missing_open" and labels["B"]["daily_no_trade_flag"]
    assert labels["B"]["minute_category"] == "unique_valid"
    assert labels["C"]["minute_category"] == "duplicate_bar"
    assert labels["D"]["daily_open_category"] == "absent_row" and labels["D"]["minute_category"] == "no_bar"
    missing = count_pairs(active, daily, None, set())
    assert missing["minute_categories"] == {"shard_unavailable": 4}


def test_duplicate_source_labels_are_rejected():
    daily = pd.DataFrame({"ticker": ["A", "A"], "open": [1., 1.], "source": ["a", "b"]})
    with pytest.raises(ValueError, match="duplicate daily"):
        count_pairs(["A"], daily, None, set())
    with pytest.raises(ValueError, match="nonempty and unique"):
        count_pairs(["A", "A"], daily.iloc[:1], None, set())
