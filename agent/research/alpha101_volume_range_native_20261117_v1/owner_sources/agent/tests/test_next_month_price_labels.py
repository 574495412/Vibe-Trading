import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.next_month_price_labels import next_month_price_returns

@pytest.fixture
def inputs():
    cal=xcals.get_calendar('XNYS',start='2023-01-01',end='2023-07-31')
    idx=cal.sessions_in_range('2023-01-03','2023-06-30')
    p=pd.DataFrame({'A':100.,'B':200.},index=idx)
    m=pd.DataFrame(False,index=idx,columns=p.columns)
    return p,m,pd.DatetimeIndex(['2023-03-31','2023-04-28','2023-05-31'])

def test_actual_monthends_price_only_no_distribution_addback(inputs):
    p,m,d=inputs;p.loc['2023-04-28','A']=98;p.loc['2023-05-31','A']=105
    r=next_month_price_returns(p,d,event_mask=m)
    assert r['returns'].loc[d[0],'A']==pytest.approx(-.02)
    assert r['returns'].loc[d[1],'A']==pytest.approx(105/98-1)
    assert [w['sessions']for w in r['windows']]==[19,22,21]

@pytest.mark.parametrize('kind',['event','missing','zero'])
def test_unknown_hold_crossings_do_not_become_zero_returns(inputs,kind):
    p,m,d=inputs
    if kind=='event':m.loc['2023-04-10','A']=True
    if kind=='missing':p.loc['2023-04-10','A']=np.nan
    if kind=='zero':p.loc['2023-04-10','A']=0
    r=next_month_price_returns(p,d,event_mask=m)['returns']
    assert np.isnan(r.loc[d[0],'A'])and r.B.notna().all()and r.loc[d[1]:,'A'].notna().all()

def test_future_endpoint_unavailable_and_prefix_invariant(inputs):
    p,m,d=inputs;full=next_month_price_returns(p,d,event_mask=m)['returns']
    cutoff=pd.Timestamp('2023-04-28')
    partial=next_month_price_returns(p.loc[:cutoff],d[:2],event_mask=m.loc[:cutoff])['returns']
    pd.testing.assert_series_equal(full.loc[d[0]],partial.loc[d[0]],check_exact=True)
    assert partial.loc[d[1]].isna().all()

def test_missing_session_rejected_and_start_day_event_not_crossing(inputs):
    p,m,d=inputs;m.loc[d[0],'A']=True
    assert next_month_price_returns(p,d,event_mask=m)['returns'].loc[d[0],'A']==0
    with pytest.raises(ValueError,match='Complete XNYS'):
        next_month_price_returns(p.drop(p.index[5]),d,event_mask=m.drop(m.index[5]))
