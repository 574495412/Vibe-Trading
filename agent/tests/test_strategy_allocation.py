import numpy as np
import pandas as pd
import pytest
from src.quantlib.strategy_allocation import allocate_strategies, allocation_features


def nav_fixture():
    idx = pd.bdate_range("2022-01-03", periods=420)
    t = np.arange(len(idx))
    returns = np.column_stack(
        [0.001 + 0.004 * np.sin(t), 0.0003 + 0.008 * np.cos(t / 3), -0.0002 + 0.003 * np.sin(t / 5)]
    )
    return pd.DataFrame(100 * np.cumprod(1 + returns, axis=0), index=idx, columns=["A", "B", "C"])


@pytest.mark.parametrize("method", ["EQ", "IV60", "MOM6", "AAA", "FAA"])
def test_past_weights_unchanged_by_future_shock(method):
    nav = nav_fixture()
    dates = nav.groupby(nav.index.to_period("M")).tail(1).index[7:10]
    before = allocate_strategies(nav, dates, method)
    altered = nav.copy()
    altered.loc[altered.index > dates[-1]] *= np.array([20.0, 0.01, 3.0])
    pd.testing.assert_frame_equal(before, allocate_strategies(altered, dates, method))
    assert before.ge(0).all().all() and before.sum(axis=1).le(1 + 1e-12).all()


def test_inverse_vol_and_calendar_month_momentum():
    nav = nav_fixture()
    day = nav.groupby(nav.index.to_period("M")).tail(1).index[9]
    f = allocation_features(nav, day)
    past = nav.loc[:day]
    months = past.groupby(past.index.to_period("M")).tail(1)
    pd.testing.assert_series_equal(f.mom6, months.iloc[-1] / months.iloc[-7] - 1, check_names=False)
    inv = 1 / past.pct_change().iloc[-60:].std(ddof=1)
    np.testing.assert_allclose(allocate_strategies(nav, [day], "IV60").iloc[0], inv / inv.sum())


def test_faa_negative_momentum_keeps_residual_cash():
    nav = nav_fixture()
    nav = 100 / (nav / nav.iloc[0]).cummax()
    # Strictly falling, with time-varying returns to avoid zero volatility.
    x = np.arange(len(nav))
    nav = pd.DataFrame(
        {str(k): 100 * np.exp(-(0.001 * (k + 1) * x + 0.0001 * np.sin(x / (k + 1)))) for k in range(3)}, index=nav.index
    )
    day = nav.groupby(nav.index.to_period("M")).tail(1).index[9]
    assert allocate_strategies(nav, [day], "FAA").iloc[0].sum() == 0


def test_missing_nav_and_insufficient_history_fail_closed():
    nav = nav_fixture()
    with pytest.raises(ValueError, match="Seven"):
        allocate_strategies(nav, [nav.index[40]], "AAA")
    nav.iloc[5, 0] = np.nan
    with pytest.raises(ValueError, match="positive"):
        allocate_strategies(nav, [nav.index[300]], "AAA")


def test_cash_sleeve_zero_vol_blocks_only_operators_using_it():
    nav = nav_fixture()
    day = nav.groupby(nav.index.to_period("M")).tail(1).index[10]
    nav.loc[nav.index <= day, "C"] = 100.0
    for mode in ["EQ", "MOM6"]:
        assert allocate_strategies(nav, [day], mode).iloc[0].sum() == pytest.approx(1.0)
    with pytest.raises(ValueError, match="UNDEFINED_INVERSE_VOL"):
        allocate_strategies(nav, [day], "IV60")
