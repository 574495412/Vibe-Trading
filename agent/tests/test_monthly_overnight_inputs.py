"""Economic input invariants: month clocks, unit changes and missing-data guards."""
from copy import deepcopy

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.monthly_overnight_inputs import monthly_overnight_inputs
from src.factors.registry import Registry


@pytest.fixture
def data():
    cal=xcals.get_calendar('XNYS',start='2023-12-01',end='2024-04-30')
    index=cal.sessions_in_range('2023-12-01','2024-04-30');columns=['A.US','B.US','C.US']
    nights=np.broadcast_to(np.array([1.001,1.002,.999]),(len(index),3))
    days=np.broadcast_to(np.array([1.003,.998,1.001]),(len(index),3))
    price=pd.DataFrame(100*np.cumprod(nights*days,axis=0),index=index,columns=columns)
    opened=pd.DataFrame(100.,index=index,columns=columns);closed=opened*days
    nominal=dict(open=opened,close=closed,high=closed.clip(lower=100)*1.01,low=closed.clip(upper=100)*.99)
    decisions=pd.DatetimeIndex(['2024-01-31','2024-02-29','2024-03-28'])
    return dict(price=price,nominal=nominal,blocked=price*0>1,decisions=decisions,
        eligible=pd.DataFrame(True,index=decisions,columns=columns),cash_dividends_included=False)


def test_independent_gross_returns_and_true_calendar_months(data):
    result=monthly_overnight_inputs(**data)
    cal=xcals.get_calendar('XNYS')
    for day in data['decisions']:
        m=day.to_period('M');n=len(cal.sessions_in_range(m.start_time,m.end_time.normalize()))
        expected=np.array([1.001,1.002,.999])**n-1
        np.testing.assert_allclose(result['panel']['overnight_monthly_return'].loc[day],expected,rtol=0,atol=2e-13)
        assert result['panel']['selection_eligible'].loc[day].all()
    assert result['panel']['overnight_monthly_return'].loc['2024-01-31','A.US']!=result['panel']['overnight_monthly_return'].loc['2024-02-29','A.US']


def test_registry_preserves_positive_characteristic(data):
    p=monthly_overnight_inputs(**data)['panel'];r=Registry().compute('core_equity_overnight_month',p)
    pd.testing.assert_frame_equal(r,p['overnight_monthly_return'])
    assert r['A.US'].gt(0).all()and r['C.US'].lt(0).all()


def test_daily_decomposition_identity(data):
    r=monthly_overnight_inputs(**data)
    product=(1+r['daily_intraday_return'])*(1+r['daily_overnight_return'])
    expected=data['price']/data['price'].shift(1)
    np.testing.assert_allclose(product.iloc[1:],expected.iloc[1:],rtol=0,atol=2e-15)


def test_arbitrary_same_day_unit_multipliers_cancel(data):
    before=monthly_overnight_inputs(**data);changed=deepcopy(data)
    multiplier=pd.DataFrame(np.where(np.arange(len(data['price']))[:,None]%2==0,2.,.125),
        index=data['price'].index,columns=['factor'])['factor']
    changed['nominal']={k:v.mul(multiplier,axis=0)for k,v in changed['nominal'].items()}
    after=monthly_overnight_inputs(**changed)
    np.testing.assert_allclose(before['panel']['overnight_monthly_return'],after['panel']['overnight_monthly_return'],rtol=0,atol=2e-13)


@pytest.mark.parametrize('field,value',[('open',np.nan),('open',0.),('close',np.inf),('high',50.),('low',150.)])
def test_one_bad_ohlc_session_invalidates_whole_month_and_recovers(data,field,value):
    data['nominal'][field].loc['2024-01-16','A.US']=value
    result=monthly_overnight_inputs(**data)['panel']
    assert pd.isna(result['overnight_monthly_return'].loc['2024-01-31','A.US'])
    assert not result['selection_eligible'].loc['2024-01-31','A.US']
    assert result['overnight_monthly_return'].loc['2024-02-29'].notna().all()
    assert result['overnight_monthly_return']['B.US'].notna().all()


def test_missing_previous_month_last_price_is_not_rolled(data):
    data['price'].loc['2023-12-29','A.US']=np.nan
    result=monthly_overnight_inputs(**data)['panel']
    assert pd.isna(result['overnight_monthly_return'].loc['2024-01-31','A.US'])
    assert result['overnight_monthly_return'].loc['2024-02-29','A.US']>0


def test_identity_boundary_carries_to_next_day_not_indefinitely(data):
    data['blocked'].loc['2024-01-31','A.US']=True
    r=monthly_overnight_inputs(**data)['panel']
    assert not r['selection_eligible'].loc[['2024-01-31','2024-02-29'],'A.US'].any()
    assert r['selection_eligible'].loc['2024-03-28','A.US']


def test_eligibility_is_not_a_zero_characteristic(data):
    data['eligible'].loc['2024-01-31','A.US']=False
    p=monthly_overnight_inputs(**data)['panel'];v=Registry().compute('core_equity_overnight_month',p)
    assert pd.isna(v.loc['2024-01-31','A.US'])and v.loc['2024-02-29','A.US']>0


def test_future_changes_and_partial_month_truncation_do_not_change_past(data):
    original=monthly_overnight_inputs(**data)
    changed=deepcopy(data);cutoff=pd.Timestamp('2024-01-31')
    changed['price'].loc[changed['price'].index>cutoff]*=7
    for v in changed['nominal'].values():v.loc[v.index>cutoff]*=3
    changed['blocked'].loc[changed['blocked'].index>cutoff]=True
    future=monthly_overnight_inputs(**changed)
    shorter=deepcopy(data);end=pd.Timestamp('2024-02-02')
    shorter['price']=shorter['price'].loc[:end];shorter['blocked']=shorter['blocked'].loc[:end]
    shorter['nominal']={k:v.loc[:end]for k,v in shorter['nominal'].items()}
    shorter['decisions']=shorter['decisions'][:1];shorter['eligible']=shorter['eligible'].iloc[:1]
    prefix=monthly_overnight_inputs(**shorter)
    for key in original['panel']:
        pd.testing.assert_frame_equal(original['panel'][key].loc[:cutoff],future['panel'][key].loc[:cutoff],check_exact=True)
        pd.testing.assert_frame_equal(original['panel'][key].loc[:cutoff],prefix['panel'][key],check_exact=True)
    assert prefix['monthly_overnight_return'].loc[pd.Period('2024-02')].isna().all()


@pytest.mark.parametrize('bad',['grid','decision','eligible','blocked','axes','dividends'])
def test_structural_contract_errors_fail_closed(data,bad):
    if bad=='grid':
        day=data['price'].index[10]
        data['price']=data['price'].drop(day);data['blocked']=data['blocked'].drop(day)
        data['nominal']={k:v.drop(day)for k,v in data['nominal'].items()}
    if bad=='decision':data['decisions']=data['decisions']-pd.Timedelta(days=1);data['eligible'].index=data['decisions']
    if bad=='eligible':data['eligible']=data['eligible'].astype('boolean');data['eligible'].iloc[0,0]=pd.NA
    if bad=='blocked':data['blocked']=data['blocked'].astype(float)
    if bad=='axes':data['nominal']['open']=data['nominal']['open'].iloc[:,::-1]
    if bad=='dividends':data['cash_dividends_included']=True
    with pytest.raises(ValueError):monthly_overnight_inputs(**data)
