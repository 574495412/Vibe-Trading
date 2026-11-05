import pandas as pd
import pytest

from research.high_quality_factors.cmu_open_coverage_audit import compare, parse_rows


def test_cmu_columns_and_missing_price_are_explicit():
    sample = b"# SYMBOL\n2005-01-03,10,1000,9,8,11\n2005-01-04,11,1000,0,8,12\n"
    parsed = parse_rows(sample, {"2005-01-03", "2005-01-04"})
    assert parsed == {"2005-01-03": 9., "2005-01-04": None}
    with pytest.raises(ValueError, match="duplicate"):
        parse_rows(sample + b"2005-01-03,10,1000,9,8,11\n", {"2005-01-03"})


def test_only_exact_ticker_and_date_count_as_possible_coverage():
    pairs = pd.DataFrame({"signal": pd.to_datetime(["2005-01-31"] * 3),
                          "next": pd.to_datetime(["2005-02-01"] * 3),
                          "ticker": ["A", "OLD-200610", "C"],
                          "original_open": [None, None, 10.]})
    reference = {("A", "2005-02-01"): 11., ("OLD", "2005-02-01"): 12.,
                 ("C", "2005-02-01"): 10.}
    result = compare(pairs, reference)["years"][0]
    assert result["original_missing_or_invalid_next_open"] == 2
    assert result["exact_label_cmu_positive_open_for_missing"] == 1
    assert result["both_sources_positive"] == result["both_positive_within_1pct_or_1cent"] == 1
