import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.monthly_dollar_volume import lagged_monthly_dollar_volume
from src.factors.zoo.core.neg_dollar_volume_lag2 import compute

@pytest.fixture
def inputs():
    cal=xcals.get_calendar('XNYS',start='2023-01-01',end='2023-07-31')
    index=cal.sessions_in_range('2023-01-03','2023-06-30')
    price=pd.DataFrame({'A':100.,'B':200.},index=index)
    volume=pd.DataFrame({'A':10.,'B':20.},index=index)
    mask=pd.DataFrame(False,index=index,columns=price.columns)
    dates=pd.DatetimeIndex(['2023-03-31','2023-04-28','2023-05-31'])
    return price,volume,mask,dates

def run(price,volume,mask,dates):
    return lagged_monthly_dollar_volume(price,volume,dates,event_mask=mask)['lagged_dollar_volume']

def test_calendar_lag_formula_and_factor_direction(inputs):
    p,v,m,d=inputs
    p.loc['2023-01-31','A']=110
    p.loc['2023-02-01':,'A']=999
    r=run(p,v,m,d)
    assert r.loc['2023-03-31','A']==20*10*110
    assert r.loc['2023-04-28','A']==19*10*999
    f=compute({'close':p.reindex(d),'monthly_dollar_volume_lag2':r})
    assert f.loc[d[0],'A']==pytest.approx(-np.log(22000))

@pytest.mark.parametrize('bad',['missing_volume','zero_volume','missing_price','event'])
def test_bad_source_month_unknown_only_at_correct_lag(inputs,bad):
    p,v,m,d=inputs
    if bad=='missing_volume':v.loc['2023-01-10','A']=np.nan
    if bad=='zero_volume':v.loc['2023-01-10','A']=0
    if bad=='missing_price':p.loc['2023-01-10','A']=np.nan
    if bad=='event':m.loc['2023-01-10','A']=True
    r=run(p,v,m,d)
    assert np.isnan(r.loc[d[0],'A'])
    assert r.loc[d[1]:,'A'].notna().all() and r.B.notna().all()

def test_missing_calendar_and_midmonth_rejected(inputs):
    p,v,m,d=inputs
    with pytest.raises(ValueError,match='Complete XNYS'):
        run(p.drop(p.index[10]),v.drop(v.index[10]),m.drop(m.index[10]),d)
    with pytest.raises(ValueError,match='Completed XNYS'):
        run(p,v,m,pd.DatetimeIndex(['2023-03-30']))

def test_prefix_future_changes_and_constant_unit_invariance(inputs):
    p,v,m,d=inputs;r=run(p,v,m,d)
    p2=p.copy();v2=v.copy();p2.loc['2023-04-03':]*=100;v2.loc['2023-04-03':]*=1000
    pd.testing.assert_frame_equal(r.loc[:d[0]],run(p2,v2,m,d[:1]),check_exact=True)
    pd.testing.assert_frame_equal(r.loc[:d[0]],run(p.loc[:d[0]],v.loc[:d[0]],m.loc[:d[0]],d[:1]),check_exact=True)
    pd.testing.assert_frame_equal(r,run(p/2,v*2,m,d),check_exact=True)

def test_initial_partial_source_month_stays_unknown(inputs):
    p,v,m,d=inputs
    r=run(p.iloc[1:],v.iloc[1:],m.iloc[1:],d)
    assert r.loc[d[0]].isna().all() and r.loc[d[1]:].notna().all().all()

def test_decisions_without_two_month_history_stay_unknown(inputs):
    p,v,m,d=inputs
    r=run(p,v,m,pd.DatetimeIndex(['2023-01-31','2023-02-28','2023-03-31']))
    assert r.iloc[:2].isna().all().all() and r.iloc[2].notna().all()
