import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry
from src.factors.zoo.core.community_hqm import monthly_returns
from src.factors.zoo.core.clenow_momentum90 import components as trend_components
from src.factors.zoo.core.downside_beta12 import components as risk_components


def test_hqm_average_ties_common_mask_and_future_independence():
    dates = pd.to_datetime(["2023-01-31", "2023-02-28"])
    columns = ["A", "B", "C", "D"]
    frame = pd.DataFrame([[1, 2, 2, 100], [3, 2, 1, 100]], index=dates, columns=columns)
    panel = {"close": frame + 100, "eligible": frame * 0 + 1}
    panel["eligible"]["D"] = 0
    for n in (1, 3, 6, 12):
        panel[f"return_{n}m"] = frame.copy()
    out = Registry().compute("core_community_hqm", panel)
    assert out.iloc[0]["A"] == pytest.approx(1 / 3)
    assert out.iloc[0]["B"] == out.iloc[0]["C"] == pytest.approx(2.5 / 3)
    assert np.isnan(out.iloc[0]["D"])
    for v in panel.values():
        v.iloc[-1] = 10000
    changed = Registry().compute("core_community_hqm", panel)
    pd.testing.assert_series_equal(out.iloc[0], changed.iloc[0])


def test_month_compounding_does_not_skip_missing_or_reset_gaps():
    dates = pd.bdate_range("2022-01-01", "2023-04-30")
    r = pd.DataFrame(0.001, index=dates, columns=["A", "B"])
    r.loc["2022-06-01", "B"] = np.nan
    out = monthly_returns(r)
    p = pd.Period("2023-01", "M")
    expected = (1 + r.loc["2022-02-01":"2023-01-31", "A"]).prod() - 1
    assert out[12].loc[p, "A"] == pytest.approx(expected)
    assert np.isnan(out[12].loc[p, "B"])
    assert pd.notna(out[3].loc[p, "B"])


def test_clenow_uses_signed_exponential_growth_and_fit():
    dates = pd.bdate_range("2023-01-02", periods=150)
    t = np.arange(len(dates))
    close = pd.DataFrame({"up": 100 * np.exp(0.001 * t), "down": 100 * np.exp(-0.001 * t), "flat": 100.0}, index=dates)
    panel = {"close": close, "price_return": close.pct_change(fill_method=None)}
    annual, fit = trend_components(panel)
    result = Registry().compute("core_clenow_momentum90", panel)
    assert result.up.iloc[-1] == pytest.approx(np.expm1(0.252))
    assert result.down.iloc[-1] == pytest.approx(np.expm1(-0.252))
    assert result.flat.iloc[-1] == 0
    assert fit.up.iloc[-1] == pytest.approx(1)
    panel["price_return"].iloc[80, 0] = np.nan
    broken = Registry().compute("core_clenow_momentum90", panel)
    assert broken.up.iloc[89:].isna().all()
    pd.testing.assert_frame_equal(result.iloc[:80], broken.iloc[:80])


def test_downside_beta_is_exante_conditional_covariance_not_zero_threshold():
    dates = pd.bdate_range("2021-01-01", "2023-03-31")
    rng = np.random.default_rng(42)
    market = pd.Series(rng.normal(0.002, 0.01, len(dates)), index=dates)
    rf = pd.Series(0.0001, index=dates)
    values = pd.DataFrame({"A": rf + 2 * market, "B": rf + 0.5 * market}, index=dates)
    panel = {
        "close": values * 0 + 100,
        "total_return": values,
        "market_excess": pd.DataFrame({s: market for s in values}),
        "risk_free": pd.DataFrame({s: rf for s in values}),
    }
    down, beta, vol = risk_components(panel)
    assert down.A.iloc[-1] == pytest.approx(2)
    assert beta.B.iloc[-1] == pytest.approx(0.5)
    altered = {k: v.copy() for k, v in panel.items()}
    altered["total_return"].loc["2023-03-01":, "A"] = -0.99
    pd.testing.assert_frame_equal(risk_components(altered)[0].loc[:"2023-02-28"], down.loc[:"2023-02-28"])
    altered["total_return"].loc["2022-05-02", "B"] = np.nan
    assert np.isnan(risk_components(altered)[0].B.iloc[-1])
    # Nonlinear exposure makes mean-threshold vs zero-threshold distinguishable.
    panel["total_return"]["A"] = rf + market + market.pow(2) * 30
    computed = risk_components(panel)[0].loc["2023-02-28", "A"]
    x = market.loc["2022-03-01":"2023-02-28"]
    y = (panel["total_return"].A - rf).reindex(x.index)
    mask = x < x.mean()
    assert computed == pytest.approx(np.cov(x[mask], y[mask], ddof=1)[0, 1] / x[mask].var())
