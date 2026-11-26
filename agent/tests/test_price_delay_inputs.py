"""Annual information clock, nested-fit oracle and unknown-year behavior."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.price_delay_inputs import annual_price_delay
from src.factors.registry import Registry


def sample():
    dates=xcals.get_calendar('XNYS').sessions_in_range('2019-01-02','2022-08-31')
    rng=np.random.default_rng(723)
    market=pd.Series(rng.normal(0,.012,len(dates)),index=dates)
    rf=pd.Series(.0001,index=dates)
    # A contemporaneous response and an exact delayed response have opposite
    # D1 extremes, despite equal unconditional volatility.
    returns=pd.DataFrame({'NOW':market+rf,'LAG':market.shift(2)+rf,
        'MIX':.6*market+.4*market.shift(1)+rng.normal(0,.004,len(dates))+rf},index=dates)
    decisions=pd.DatetimeIndex(['2020-06-30','2020-07-31','2020-12-31','2021-06-30','2021-07-30','2022-07-29'])
    return returns,market,rf,decisions


def test_annual_july_clock_and_independent_scalar_nested_regression():
    returns,market,rf,dates=sample();result=annual_price_delay(returns,market,rf,dates)
    assert result['full'].loc['2020-06-30'].isna().all() # prior annual window unavailable
    for name in ['restricted','full']:
        assert result[name].loc['2020-07-31'].equals(result[name].loc['2021-06-30'])
    rows=(returns.index>='2019-07-01')&(returns.index<='2020-06-30')
    x=np.column_stack([np.ones(rows.sum()),*[market.shift(i).loc[rows].to_numpy() for i in range(5)]])
    for symbol in returns:
        y=(returns[symbol]-rf).loc[rows].to_numpy();sst=sum((y-y.mean())**2)
        for name,design in [('restricted',x[:,:2]),('full',x)]:
            coefficient=np.linalg.solve(design.T@design,design.T@y)
            expected=1-sum((y-design@coefficient)**2)/sst
            assert result[name].at[pd.Timestamp('2020-07-31'),symbol]==pytest.approx(expected,abs=2e-13)
    panel={'close':result['full']*0+100,'delay_r2_restricted':result['restricted'],'delay_r2_full':result['full']}
    value=Registry().compute('core_equity_price_delay',panel)
    assert value.loc['2020-07-31','NOW']==pytest.approx(0,abs=1e-12)
    assert value.loc['2020-07-31','LAG']>.9


def test_future_july_and_later_returns_cannot_revise_completed_fit():
    r,m,rf,dates=sample();before=annual_price_delay(r,m,rf,dates)
    r.loc[r.index>'2020-06-30']*=-11;m.loc[m.index>'2020-06-30']*=13
    after=annual_price_delay(r,m,rf,dates)
    for name in ['restricted','full']:
        pd.testing.assert_frame_equal(before[name].loc['2020-07-31':'2021-06-30'],after[name].loc['2020-07-31':'2021-06-30'],check_exact=True)


def test_missing_new_annual_fit_invalidates_old_value_without_row_dropping():
    r,m,rf,dates=sample();r.loc['2021-02-03','MIX']=np.nan
    out=annual_price_delay(r,m,rf,dates)
    assert pd.notna(out['full'].loc['2021-06-30','MIX'])
    assert pd.isna(out['full'].loc['2021-07-30','MIX'])
    assert pd.notna(out['full'].loc['2022-07-29','MIX'])


def test_market_hole_singular_design_and_constant_stock_remain_unknown():
    r,m,rf,dates=sample()
    with pytest.raises(ValueError,match='session grid'):
        annual_price_delay(r.drop(r.index[30]),m.drop(m.index[30]),rf.drop(r.index[30]),dates)
    assert annual_price_delay(r,m*0,rf,dates)['full'].isna().all().all()
    r['CONSTANT']=rf
    assert annual_price_delay(r,m,rf,dates)['full']['CONSTANT'].isna().all()


def test_native_ratio_rejects_impossible_or_unidentified_r_squared():
    r,m,rf,dates=sample();shape=(len(dates),1)
    panel={'close':pd.DataFrame(100.,index=dates,columns=['A']),
        'delay_r2_restricted':pd.DataFrame([.2,.6,-.1,.1,np.nan,.2],index=dates,columns=['A']),
        'delay_r2_full':pd.DataFrame([.5,.5,.5,0,.5,np.nan],index=dates,columns=['A'])}
    values=Registry().compute('core_equity_price_delay',panel)
    assert values.iloc[0,0]==pytest.approx(.6)
    assert values.iloc[1:,0].isna().all()
