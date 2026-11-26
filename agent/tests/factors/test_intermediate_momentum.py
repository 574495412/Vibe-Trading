import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry


def test_uses_completed_calendar_month_ends_and_preserves_missing_endpoints():
    dates = pd.bdate_range("2022-01-03", "2025-06-30")
    close = pd.DataFrame({"A": np.arange(len(dates), dtype=float) + 100}, index=dates)
    # November's market month-end exists even when the stock's own quote is missing.
    close["B"] = close["A"]
    close.loc["2023-11-30", "B"] = np.nan
    registry = Registry()
    scores = registry.compute("core_intermediate_momentum_12_7", {"close": close})
    expected = close.at["2023-11-30", "A"] / close.at["2023-05-31", "A"] - 1
    assert scores.at["2024-05-31", "A"] == pytest.approx(expected)
    assert scores.at["2024-05-01", "A"] == pytest.approx(expected)
    assert np.isnan(scores.at["2024-05-31", "B"])

    prefix = close.loc[:"2024-05-31"]
    before = registry.compute("core_intermediate_momentum_12_7", {"close": prefix})
    pd.testing.assert_frame_equal(before, scores.loc[prefix.index])
