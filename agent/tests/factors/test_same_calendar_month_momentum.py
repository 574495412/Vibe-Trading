import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry


def test_observes_only_prior_execution_months_and_needs_two_valid_years():
    dates = pd.bdate_range("2020-01-02", "2025-06-30")
    close = pd.DataFrame({"A": np.arange(len(dates), dtype=float) + 100}, index=dates)
    close["B"] = close["A"]
    close["C"] = close["A"]
    close.loc["2021-04-30", ["B", "C"]] = np.nan
    close.loc["2022-04-29", "C"] = np.nan
    registry = Registry()
    factor_id = "core_same_calendar_month_momentum"
    full = registry.compute(factor_id, {"close": close})
    april_returns = [
        close.at[end, "A"] / close.at[start, "A"] - 1
        for end, start in [("2021-04-30", "2021-03-31"), ("2022-04-29", "2022-03-31"), ("2023-04-28", "2023-03-31")]
    ]
    assert full.at["2024-03-29", "A"] == pytest.approx(np.mean(april_returns))
    assert full.at["2024-03-29", "B"] == pytest.approx(np.mean(april_returns[1:]))
    assert np.isnan(full.at["2024-03-29", "C"])
    prefix = close.loc[:"2024-03-29"]
    pd.testing.assert_frame_equal(registry.compute(factor_id, {"close": prefix}), full.loc[prefix.index])
