"""Verify timing and no-fill semantics of the variance budget estimator."""
import statistics

import numpy as np
import pandas as pd
import pytest

from src.quantlib.volatility_budget import monthly_variance_budget, prewindow_constant


@pytest.fixture
def daily():
    dates=pd.bdate_range('2021-01-01','2024-06-28')
    rng=np.random.default_rng(25)
    return pd.Series(rng.normal(0,.015,len(dates)),index=dates)


def test_normalization_excludes_formation_month_and_clips_exposure(daily):
    day=pd.Period('2023-06','M')
    periods=daily.index.to_period('M')
    daily.loc[periods==day] *= 7
    result=monthly_variance_budget(daily)
    history=[statistics.variance(daily.loc[periods==day-lag]) for lag in range(1,13)]
    risk=statistics.variance(daily.loc[periods==day])
    assert result.at[day,'reference']==pytest.approx(statistics.median(history))
    assert result.at[day,'adaptive']==pytest.approx(.5+.5*statistics.median(history)/risk)
    assert result.adaptive.dropna().between(.5,1).all()


def test_missing_return_or_month_invalidates_full_reference(daily):
    month=pd.Period('2022-05','M')
    periods=daily.index.to_period('M')
    missing=monthly_variance_budget(daily.loc[periods!=month])
    assert missing.loc[month:month+12,'adaptive'].isna().all()
    assert pd.notna(missing.at[month+13,'adaptive'])
    daily.loc[daily.index[periods==month][0]]=np.nan
    assert pd.isna(monthly_variance_budget(daily).at[month,'variance'])


def test_pre_window_constant_ignores_evaluation_month_and_later(daily):
    first=pd.Period('2023-06','M')
    before=monthly_variance_budget(daily).adaptive
    after=daily.copy()
    after.loc[after.index.to_period('M')>=first] *= 8
    changed=monthly_variance_budget(after).adaptive
    assert prewindow_constant(before,first)==prewindow_constant(changed,first)
    pd.testing.assert_series_equal(before.loc[:first-1],changed.loc[:first-1],check_exact=True)
    with pytest.raises(ValueError,match='pre-window'):
        prewindow_constant(before,pd.Period('2021-12','M'))
