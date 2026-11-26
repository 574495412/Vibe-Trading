"""Verify lag, shared complete-window eligibility and OLS arithmetic."""
import zipfile

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.monthly_volatility_inputs import (
    lagged_monthly_moments,
    read_french_daily,
    session_returns,
)
from src.factors.registry import Registry


def inputs():
    cal = xcals.get_calendar('XNYS')
    dates = cal.sessions_in_range('2024-01-01','2024-04-30')
    rng = np.random.default_rng(31)
    regressors = pd.DataFrame(rng.normal(0, .01, (len(dates), 3)), index=dates)
    returns = pd.DataFrame({'A':.002 + regressors @ [.7, -.1, .3] + rng.normal(0,.007,len(dates)),
                            'B':rng.normal(0,.01,len(dates))}, index=dates)
    decisions = dates[dates.isin(['2024-02-29','2024-03-28','2024-04-30'])]
    return returns, regressors, decisions


@pytest.mark.parametrize('num_regressors',[1,3])
def test_previous_month_risk_matches_independent_ols(num_regressors):
    returns, regressors, decisions = inputs()
    regressors = regressors.iloc[:, :num_regressors]
    panel, coverage = lagged_monthly_moments(returns,regressors,decisions)
    panel['close'] = pd.DataFrame(100.,index=decisions,columns=returns.columns)
    registry = Registry()
    residual = registry.compute('core_equity_residual_volatility_monthly', panel)
    total = registry.compute('core_equity_total_volatility_monthly', panel)
    for day, info in zip(decisions,coverage,strict=True):
        month = day.to_period('M') - 1
        chosen = returns.index.to_period('M') == month
        design = np.column_stack([np.ones(chosen.sum()),regressors.loc[chosen]])
        for symbol in returns:
            y = returns.loc[chosen,symbol].to_numpy()
            beta = np.linalg.lstsq(design,y,rcond=None)[0]
            assert residual.at[day,symbol] == pytest.approx(-np.std(y-design@beta,ddof=1),abs=1e-13)
            assert total.at[day,symbol] == pytest.approx(-np.std(y,ddof=1),abs=1e-13)
        assert info['formation_month'] == str(month)
    returns.loc['2024-02':] *= 2
    regressors.loc['2024-02':] *= 3
    changed, _ = lagged_monthly_moments(returns,regressors,decisions)
    for field, values in changed.items():
        pd.testing.assert_series_equal(values.iloc[0],panel[field].iloc[0])


def test_missing_and_singular_months_keep_unknowns_without_carry():
    returns, regressors, decisions = inputs()
    returns.loc['2024-01-03','B'] = np.nan
    regressors.loc['2024-02'] = 0.
    moments, coverage = lagged_monthly_moments(returns,regressors,decisions)
    assert moments['prior_total_variance'].notna().to_numpy().tolist() == [[True,False],[False,False],[True,True]]
    assert coverage[1]['status'] == 'singular_or_ill_conditioned'
    with pytest.raises(ValueError,match='final market session'):
        lagged_monthly_moments(returns,regressors,pd.DatetimeIndex(['2024-02-28']))


def test_action_month_and_discontinuous_close_are_censored():
    daily, _, _ = inputs()
    prices = (1+daily).cumprod()*100
    segments = pd.DataFrame(0,index=prices.index,columns=prices.columns)
    segments.loc['2024-02-07':,'B'] = 1
    actions = [dict(symbol='A',date='2024-02-01',kind='split')]
    returns, flags = session_returns(prices,market='XNYS',nonordinary_actions=actions,segments=segments)
    assert flags == [('A','2024-02')]
    assert returns.loc['2024-02','A'].isna().all()
    assert pd.isna(returns.loc['2024-02-07','B']) and pd.notna(returns.loc['2024-02-08','B'])
    with pytest.raises(ValueError,match='all sessions'):
        session_returns(prices.drop(pd.Timestamp('2024-02-07')),market='XNYS')


def test_french_zip_parses_decimal_returns_and_rejects_wrong_vintage(tmp_path):
    path = tmp_path/'daily.zip'
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('F-F_Research_Data_Factors_daily.csv',
                         'This file was created by using the 202609 CRSP database.\n'
                         ',Mkt-RF,SMB,HML,RF\n20260929,1.20,-99.99,-999,0.01\n20260930,0,1,2,0\n')
    result = read_french_daily(path,expected_vintage='202609')
    assert result.loc['2026-09-29','Mkt-RF'] == .012
    assert result.loc['2026-09-29','RF'] == .0001
    assert result.loc['2026-09-29',['SMB','HML']].isna().all()
    with pytest.raises(ValueError,match='vintage'):
        read_french_daily(path,expected_vintage='202608')


def test_verified_closure_must_be_an_unobserved_market_session():
    daily, _, _ = inputs()
    prices = (1 + daily).cumprod() * 100
    date = pd.Timestamp('2024-02-07')
    observed = prices.drop(date)
    returns, _ = session_returns(observed,market='XNYS',verified_closures=[date])
    assert returns.loc['2024-02-08','B'] == pytest.approx(
        prices.loc['2024-02-08','B'] / prices.loc['2024-02-06','B'] - 1
    )
    with pytest.raises(ValueError,match='without observed bars'):
        session_returns(prices,market='XNYS',verified_closures=[date])
    with pytest.raises(ValueError,match='calendar sessions'):
        session_returns(observed,market='XNYS',verified_closures=['2024-02-10'])
