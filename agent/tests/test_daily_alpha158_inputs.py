import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.alpha158_model_inputs import monthly_alpha158_inputs,daily_alpha158_inputs
from src.factors.registry import Registry

def fixture():
    cal=xcals.get_calendar('XNYS',start='2024-01-01',end='2024-07-10')
    dates=cal.sessions_in_range('2024-01-02','2024-06-28');time=np.arange(len(dates),dtype=float)[:,None]
    price=pd.DataFrame(30+time*np.array([[.07,.11,-.03]])+np.sin(time/4),index=dates,columns=list('ABC'))
    nominal=dict(close=price*2,open=price*1.99,high=price*2.03,low=price*1.96)
    volume=price*100+np.arange(len(dates))[:,None]%7;blocked=pd.DataFrame(False,index=dates,columns=price.columns)
    ends=price.groupby(price.index.to_period('M')).tail(1).index
    return nominal,price,volume,blocked,pd.DataFrame(True,index=ends,columns=price.columns)

def test_daily_inputs_preserve_all_month_end_values():
    o,p,v,b,e=fixture();daily=pd.DataFrame(True,index=p.index,columns=p.columns);r=Registry()
    old=monthly_alpha158_inputs(o,p,v,b,e,r);new=daily_alpha158_inputs(o,p,v,b,daily,r)
    for name in old:pd.testing.assert_frame_equal(old[name],new[name].reindex(e.index),check_exact=True)
    assert new['VWAP0'].isna().all().all()and len(new)==158
    with pytest.raises(ValueError,match='monthly endpoints'):
        monthly_alpha158_inputs(o,p,v,b,daily,r)

def test_midmonth_source_future_perturbation_and_prefix_exact():
    o,p,v,b,e=fixture();day=p.index[-12];dates=p.index[-30:];eligible=pd.DataFrame(True,index=dates,columns=p.columns);r=Registry()
    original=daily_alpha158_inputs(o,p,v,b,eligible,r);changed={k:f.copy()for k,f in o.items()}
    for f in changed.values():f.loc[f.index>day]*=11
    p2=p.copy();v2=v.copy();b2=b.copy();p2.loc[p.index>day]*=7;v2.loc[v.index>day]*=13;b2.loc[b.index>day]=True
    later=daily_alpha158_inputs(changed,p2,v2,b2,eligible.loc[:day],r)
    short=daily_alpha158_inputs({k:f.loc[:day]for k,f in o.items()},p.loc[:day],v.loc[:day],b.loc[:day],eligible.loc[:day],r)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[:day],later[name],check_exact=True)
        pd.testing.assert_frame_equal(original[name].loc[:day],short[name],check_exact=True)

def test_daily_eligibility_and_bad_windows_stay_unknown():
    o,p,v,b,e=fixture();dates=p.index[-30:];eligible=pd.DataFrame(True,index=dates,columns=p.columns)
    eligible.iloc[-1,0]=False;b.iloc[-5,1]=True;o['close'].iloc[-4,2]=np.nan
    result=daily_alpha158_inputs(o,p,v,b,eligible,Registry())
    assert all(pd.isna(f.iloc[-1,0])for f in result.values())
    assert pd.isna(result['MA20'].iloc[-1,1])and pd.isna(result['MA20'].iloc[-1,2])
