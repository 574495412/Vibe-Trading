import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.hrp_inputs import hrp_price_window


def sample():
    index=xcals.get_calendar('XNYS').sessions_in_range('2020-01-02','2023-12-29')
    values=np.random.default_rng(41).normal(0,.01,(len(index),3))
    price=pd.DataFrame(np.exp(np.cumsum(values,axis=0)),index=index,columns=['C','A','B'])
    return price,pd.DataFrame(False,index=index,columns=price.columns)


def test_exact_formation_window_and_no_future_price_or_event_use():
    p,e=sample();day=p.index[600]
    base=hrp_price_window(p,e,['B','A'],as_of=day)
    assert len(base)==252 and list(base)==['A','B']and base.index[-1]==day
    changed=p.copy();changed.loc[changed.index>day]*=100.
    later=e.copy();later.loc[later.index>day]=True
    pd.testing.assert_frame_equal(base,hrp_price_window(changed,later,['B','A'],as_of=day),check_exact=True)
    pd.testing.assert_frame_equal(base,hrp_price_window(p.loc[:day],e.loc[:day],['B','A'],as_of=day),check_exact=True)


def test_listwise_missing_and_nonordinary_event_days_are_not_zero():
    p,e=sample();day=p.index[-1];e.iloc[-30,0]=True;p.iloc[-15,1]=np.nan
    r=hrp_price_window(p,e,['C','A'],as_of=day)
    assert len(r)==249 and p.index[-30]not in r.index and p.index[-15]not in r.index and p.index[-14]not in r.index
    assert set(r)=={'A','C'}


def test_insufficient_history_and_joint_observations_fail_without_fallback():
    p,e=sample()
    with pytest.raises(ValueError):hrp_price_window(p,e,['A','B'],as_of=p.index[200])
    p.iloc[-220:,:]=np.nan
    with pytest.raises(ValueError):hrp_price_window(p,e,['A','B'],as_of=p.index[-1])


@pytest.mark.parametrize('names',[['A','A'],['A'],['MISSING','A']])
def test_selected_stock_identity_is_not_dropped(names):
    p,e=sample()
    with pytest.raises(ValueError):hrp_price_window(p,e,names,as_of=p.index[-1])


def test_zero_risk_and_unknown_event_state_rejected():
    p,e=sample();p.loc[:,'A']=1.
    with pytest.raises(ValueError):hrp_price_window(p,e,['A','B'],as_of=p.index[-1])
    p,e=sample();e=e.astype('boolean');e.iloc[-20,0]=pd.NA
    with pytest.raises(ValueError):hrp_price_window(p,e,['A','C'],as_of=p.index[-1])
