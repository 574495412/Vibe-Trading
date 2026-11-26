"""Log-return definition, calendar information clock, unknowns and moment oracle."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.coskew_inputs import trailing_coskewness
from src.factors.registry import Registry


def sample():
    index=xcals.get_calendar('XNYS').sessions_in_range('2019-01-02','2022-01-31')
    rng=np.random.default_rng(881)
    log_market=rng.normal(0,.012,len(index));rf=pd.Series(.0003,index=index)
    market=pd.Series(np.expm1(log_market+np.log1p(rf))-rf,index=index)
    square=15*(log_market**2-np.mean(log_market**2))
    stock=pd.DataFrame({'SQUARE':np.expm1(square+np.log1p(rf)),
                        'NEGATIVE':np.expm1(-square+np.log1p(rf))},index=index)
    decisions=pd.DatetimeIndex(['2020-12-31','2021-01-29','2021-12-31','2022-01-31'])
    return stock,market,rf,decisions


def factor(moment):
    return Registry().compute('core_equity_neg_coskewness_12m',dict(close=moment['cross']*0+100,
        coskew_cross=moment['cross'],coskew_stock_second=moment['stock_second'],coskew_market_second=moment['market_second']))


def test_independent_scalar_population_moments_and_fixed_negative_direction():
    r,m,rf,dates=sample();out=trailing_coskewness(r,m,rf,dates)
    for day in dates:
        start=(day.to_period('M')-11).start_time;mask=(r.index>=start)&(r.index<=day)
        market=[np.log1p(m.at[d]+rf.at[d])-np.log1p(rf.at[d]) for d in r.index[mask]]
        mean=sum(market)/len(market);market=[v-mean for v in market]
        for s in r:
            values=[np.log1p(r.at[d,s])-np.log1p(rf.at[d]) for d in r.index[mask]]
            mean=sum(values)/len(values);values=[v-mean for v in values]
            cross=sum(v*w*w for v,w in zip(values,market))/len(values)
            stock2=sum(v*v for v in values)/len(values);market2=sum(v*v for v in market)/len(market)
            assert out['cross'].at[day,s]==pytest.approx(cross,abs=1e-19)
            assert factor(out).at[day,s]==pytest.approx(-cross/(np.sqrt(stock2)*market2),abs=2e-13)
    assert factor(out)['SQUARE'].lt(0).all() and factor(out)['NEGATIVE'].gt(0).all()


def test_future_data_does_not_change_completed_month_and_monthly_window_rolls():
    r,m,rf,dates=sample();before=trailing_coskewness(r,m,rf,dates)
    r.loc[r.index>'2020-12-31']*=3;m.loc[m.index>'2020-12-31']*=2
    after=trailing_coskewness(r,m,rf,dates)
    for name in ('cross','stock_second','market_second'):
        pd.testing.assert_series_equal(before[name].iloc[0],after[name].iloc[0],check_exact=True)
    assert before['coverage'][0]['start']=='2020-01-01'
    assert before['coverage'][1]['start']=='2020-02-01'


def test_missing_return_invalidates_window_and_expires_without_carry():
    r,m,rf,dates=sample();r.loc['2020-02-03','SQUARE']=np.nan
    out=trailing_coskewness(r,m,rf,dates)
    assert out['cross'].loc[:'2021-01-29','SQUARE'].isna().all()
    assert out['cross'].loc['2021-12-31':,'SQUARE'].notna().all()
    assert out['cross']['NEGATIVE'].notna().all()


def test_truncated_year_market_holes_and_invalid_log_domains_stay_unknown():
    r,m,rf,dates=sample();start='2020-02-03'
    truncated=trailing_coskewness(r.loc[start:],m.loc[start:],rf.loc[start:],dates)['cross']
    assert truncated.iloc[0].isna().all()
    assert truncated.iloc[1].notna().all() # February2020-January2021 is complete
    m.loc['2020-02-03']=np.nan
    assert trailing_coskewness(r,m,rf,dates)['cross'].iloc[:2].isna().all().all()
    r,m,rf,dates=sample();r.loc['2020-02-03','SQUARE']=-1
    assert trailing_coskewness(r,m,rf,dates)['cross']['SQUARE'].iloc[:2].isna().all()


def test_degenerate_market_stock_and_unbounded_registry_value():
    r,m,rf,dates=sample()
    assert trailing_coskewness(r,rf*0,rf,dates)['cross'].isna().all().all()
    r['FLAT']=rf
    assert trailing_coskewness(r,m,rf,dates)['cross']['FLAT'].isna().all()
    f=pd.DataFrame([4.,np.nan,1.,1.],columns=['A'])
    panel=dict(close=f*0+100,coskew_cross=f,coskew_stock_second=f*0+1,coskew_market_second=f*0+1)
    panel['coskew_stock_second'].iloc[2]=0;panel['coskew_market_second'].iloc[3]=-1
    out=Registry().compute('core_equity_neg_coskewness_12m',panel)
    assert out.iloc[0,0]==-4 and out.iloc[1:,0].isna().all()


@pytest.mark.parametrize('change',['hole','nonmonthend','unaligned','empty'])
def test_axes_and_observation_clock_reject_invalid_inputs(change):
    r,m,rf,dates=sample()
    if change=='hole':r=r.drop(r.index[100]);m=m.reindex(r.index);rf=rf.reindex(r.index)
    if change=='nonmonthend':dates=pd.DatetimeIndex(['2020-12-30'])
    if change=='unaligned':m=m.iloc[1:]
    if change=='empty':dates=pd.DatetimeIndex([])
    with pytest.raises(ValueError):trailing_coskewness(r,m,rf,dates)
