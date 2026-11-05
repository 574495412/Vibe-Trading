import numpy as np
import pandas as pd
import pytest
from .factors import downside_risk,signed_trend_r2,price_factors,percentile,targets


def test_signed_trend_distinguishes_smooth_rise_fall_and_flat():
    frame=pd.DataFrame({'up':np.exp(np.arange(140)/100),'down':np.exp(-np.arange(140)/100),'flat':1.})
    values=signed_trend_r2(frame).iloc[-1]
    assert values['up']==pytest.approx(1.) and values['down']==pytest.approx(-1.)
    assert np.isnan(values['flat'])


def test_downside_uses_zero_updays_not_conditional_negative_day_mean():
    frame=pd.DataFrame({'A':[100,110,99,108.9]})
    assert downside_risk(frame,3).iloc[-1,0]==pytest.approx(-np.sqrt(.01/3))


def test_missing_bar_invalidates_full_window():
    frame=pd.DataFrame({'A':np.exp(np.arange(200)/100)})
    frame.iloc[140,0]=np.nan
    assert np.isnan(signed_trend_r2(frame).iloc[-1,0])
    assert np.isnan(downside_risk(frame).iloc[-1,0])


def test_future_prices_never_change_earlier_factor_values():
    rng=np.random.default_rng(31); index=pd.date_range('2020-01-01',periods=450,tz='UTC')
    prices=pd.DataFrame(np.exp(rng.normal(0,.01,(450,3)).cumsum(axis=0)),index=index,columns=list('ABC'))
    bench=pd.Series(np.exp(rng.normal(0,.01,450).cumsum()),index=index)
    original=price_factors(prices,bench)
    prices.iloc[400:]*=2; bench.iloc[400:]*=3
    after=price_factors(prices,bench)
    for name in original: pd.testing.assert_frame_equal(original[name].iloc[:400],after[name].iloc[:400])


def test_ties_stay_equal_and_negative_scores_are_known():
    ranks=percentile({'A':-2.,'B':-2.,'C':-1.})
    assert ranks['A']==ranks['B']<ranks['C']
    symbols=list('ABCDEFGHIJ'); q=targets(symbols,symbols,{s:-i-1 for i,s in enumerate(symbols)})
    assert q['selected']==symbols[:5]
    assert sum(map(float,q['weights'].values()))==pytest.approx(.8)


def test_missing_active_budget_and_retired_base_stay_cash():
    symbols=list('ABCDEFGHIJ'); eligible=symbols[:-1]
    q=targets(symbols,eligible,{s:i for i,s in enumerate(symbols[:4])})
    assert q['selected']==[] and q['weights']['J']=='0'
    assert sum(map(float,q['weights'].values()))==pytest.approx(.288)
    with pytest.raises(ValueError):percentile({'A':np.nan})
