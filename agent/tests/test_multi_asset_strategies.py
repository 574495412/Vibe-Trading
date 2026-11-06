import numpy as np
import pandas as pd
from src.quantlib.multi_asset_strategies import monthly_trend, asset_momentum, combine_pool


def test_monthly_trend_uses_only_completed_closes():
    months = pd.date_range("2020-01-31", periods=15, freq="ME")
    x = pd.Series(np.arange(1.0, 16.0), index=months)
    gate = monthly_trend(x, months)
    assert gate.iloc[:9].eq(0).all() and gate.iloc[9:].eq(1).all()
    shocked = x.copy()
    shocked.iloc[12:] = 0.01
    pd.testing.assert_series_equal(monthly_trend(shocked, months).iloc[:12], gate.iloc[:12])
    missing = x.copy()
    missing.iloc[12] = np.nan
    assert monthly_trend(missing, months).iloc[12] == 0


def test_momentum_calendar_window_ties_and_scale_invariance():
    months = pd.date_range("2020-01-31", periods=14, freq="ME")
    x = pd.DataFrame({"B": np.arange(1.0, 15.0), "A": np.arange(1.0, 15.0), "C": np.ones(14)}, index=months)
    result = asset_momentum(x, months, top_n=1)
    assert result.iloc[:12].sum().sum() == 0
    assert result.A.iloc[12:].eq(1).all() and result.B.sum() == 0
    scaled = x * pd.Series({"A": 20.0, "B": 0.1, "C": 1e4})
    pd.testing.assert_frame_equal(result, asset_momentum(scaled, months, top_n=1))
    altered = x.copy()
    altered.iloc[-1] = 1e9
    pd.testing.assert_frame_equal(result.iloc[:-1], asset_momentum(altered, months, top_n=1).iloc[:-1])


def test_pool_nets_overlap_and_preserves_cash_slots():
    idx = pd.date_range("2025-01-01", periods=2)

    def f(a, b):
        return pd.DataFrame({"E": [a, a], "G": [b, b]}, index=idx)

    sleeves = {"INCUMBENT": f(1, 0), "ORIGINAL": f(0.8, 0), "REV": f(0.8, 0), "GOLD": f(0, 1), "BOND": f(0, 0)}
    fixed = combine_pool(sleeves, pd.Series([1.0, 0.0], index=idx), "EQ5")
    assert np.allclose(fixed.sum(axis=1), 0.72)
    assert np.allclose(fixed.E, 0.52)
    switched = combine_pool(sleeves, pd.Series([1.0, 0.0], index=idx), "REGIME")
    assert np.allclose(switched.iloc[0], [2.6 / 3, 0])
    assert np.allclose(switched.iloc[1], [0, 0.5])
