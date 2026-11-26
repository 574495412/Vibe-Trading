"""Independent skewness arithmetic, observation clocks and variance parity."""
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest
from scipy.stats import skew

from backtest.loaders.monthly_volatility_inputs import lagged_monthly_moments
from src.factors.registry import Registry


def sample():
    dates = xcals.get_calendar("XNYS").sessions_in_range("2024-01-01", "2024-04-30")
    rng = np.random.default_rng(322)
    x = pd.DataFrame(rng.normal(0, .01, (len(dates), 3)), index=dates)
    y = pd.DataFrame({"A": .002 + x @ [.7, -.1, .3] + rng.exponential(.007, len(dates)),
                      "B": rng.normal(0, .01, len(dates))}, index=dates)
    decisions = dates[dates.isin(["2024-02-29", "2024-03-28", "2024-04-30"])]
    return y, x, decisions


@pytest.mark.parametrize("dimensions", [1, 3])
def test_independent_scipy_ols_and_default_output_parity(dimensions):
    y, x, days = sample()
    x = x.iloc[:, :dimensions]
    default, coverage = lagged_monthly_moments(y, x, days)
    actual, optional_coverage = lagged_monthly_moments(y, x, days, include_skewness=True)
    assert coverage == optional_coverage
    assert len(default) == 2 and len(actual) == 4
    for key in default:
        pd.testing.assert_frame_equal(default[key], actual[key], check_exact=True)
    for day in days:
        mask = y.index.to_period("M") == day.to_period("M") - 1
        design = np.column_stack([np.ones(mask.sum()), x.loc[mask]])
        for symbol in y:
            values = y.loc[mask, symbol].to_numpy()
            residual = values - design @ np.linalg.lstsq(design, values, rcond=None)[0]
            assert actual["prior_residual_skewness"].at[day, symbol] == pytest.approx(skew(residual, bias=True), abs=1e-12)
            assert actual["prior_total_skewness"].at[day, symbol] == pytest.approx(skew(values, bias=True), abs=1e-12)
    panel = dict(actual, close=pd.DataFrame(100., index=days, columns=y.columns))
    registry = Registry()
    for label in ("residual", "total"):
        factor = registry.compute(("core_equity_neg_resid_skew_monthly" if label == "residual" else "core_equity_neg_total_skew_monthly"), panel)
        pd.testing.assert_frame_equal(factor, -actual[f"prior_{label}_skewness"])


def test_missing_singular_and_degenerate_windows_stay_unknown():
    y, x, days = sample()
    y["EXACT"] = 3 * x[0] + .001
    y["CONSTANT"] = .02
    y.loc["2024-01-03", "B"] = np.nan
    x.loc["2024-02"] = 0
    actual, coverage = lagged_monthly_moments(y, x, days, include_skewness=True)
    assert coverage[1]["status"] == "singular_or_ill_conditioned"
    assert actual["prior_total_skewness"].iloc[1].isna().all()
    assert actual["prior_residual_skewness"].EXACT.isna().all()
    for field in ("prior_total_skewness", "prior_residual_skewness"):
        assert pd.isna(actual[field].iloc[0].B)
        assert actual[field].CONSTANT.isna().all()
        assert np.isfinite(actual[field].iloc[-1].A)


def test_future_returns_and_regressors_cannot_change_prior_decisions():
    y, x, days = sample()
    original, _ = lagged_monthly_moments(y, x, days, include_skewness=True)
    y.loc["2024-02":] *= -7
    x.loc["2024-02":] *= 4
    changed, _ = lagged_monthly_moments(y, x, days, include_skewness=True)
    for key in original:
        pd.testing.assert_series_equal(original[key].iloc[0], changed[key].iloc[0], check_exact=True)
