"""Monthly decimal variance inputs, exact observations and native source clocks."""
import hashlib
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.cboe_vix import cboe_vix_session_inputs
from backtest.loaders.monthly_variance_gap import monthly_variance_gap_inputs


def fixture(start='2023-12-29',end='2024-12-03'):
    cal = xcals.get_calendar('XNYS',start='2023-12-01',end='2024-12-20')
    days = cal.sessions_in_range(start,end)
    spy = pd.Series(100*np.exp(np.arange(len(days))*.001),index=days,name='close')
    body = ('DATE,OPEN,HIGH,LOW,CLOSE\n'+'\n'.join(
        day.strftime('%m/%d/%Y')+',20,21,19,20' for day in days)+'\n').encode()
    vix = cboe_vix_session_inputs(body,days,source_sha256=hashlib.sha256(body).hexdigest())['data']
    decisions = pd.DatetimeIndex(['2024-02-29','2024-03-28','2024-11-29'])
    executions = cal.sessions_in_range('2024-01-02','2024-12-02')
    return spy,vix,decisions,executions,cal


def run(spy,vix,decisions,executions):
    return monthly_variance_gap_inputs(spy,vix,decisions,executions)


def test_known_decimal_formula_full_calendar_counts_and_output_schema():
    spy,vix,decisions,executions,cal=fixture()
    result=run(spy,vix,decisions,executions)
    assert result.index.tolist()==[cal.next_session(d) for d in decisions]
    assert result.index.name=='execution'
    assert list(result)==['decision','source_session','vixpoint','iv','rv','variance_gap',
        'observation_known','reason','spy_available_at','vix_available_at','joint_available_at',
        'execution_at','rv_session_count']
    for _,row in result.iterrows():
        month=row.decision.to_period('M');n=len(cal.sessions_in_range(month.start_time,month.end_time.normalize()))
        assert row.iv==pytest.approx(.2**2/12,abs=1e-16)
        assert row.rv==pytest.approx(n*.001**2,abs=1e-16)
        assert row.variance_gap==pytest.approx(row.iv-row.rv,abs=1e-16)
        assert row.rv_session_count==n and row.observation_known
        assert row.source_session==row.decision and row.reason=='known'
        assert row.joint_available_at<row.execution_at
    assert 'budget' not in result


def test_zero_realized_variance_is_known_and_prices_have_no_level_unit():
    spy,vix,decisions,executions,_=fixture();spy[:]=100.
    result=run(spy,vix,decisions,executions)
    assert result.rv.eq(0).all() and result.observation_known.all()
    assert result.variance_gap.eq(result.iv).all()
    original=fixture()[0]
    a=run(original,vix,decisions,executions)
    b=run(original*1000,vix,decisions,executions)
    np.testing.assert_allclose(a[['rv','iv','variance_gap']],b[['rv','iv','variance_gap']],atol=1e-16,rtol=0)


def test_month_first_return_includes_previous_actual_close_and_overnight_jump():
    spy,vix,_,executions,_=fixture();spy[:]=100.
    spy.loc['2024-02-01':]=200.
    row=run(spy,vix,pd.DatetimeIndex(['2024-02-29']),executions).iloc[0]
    assert row.rv==pytest.approx(math.log(2.)**2,abs=1e-15)
    # There is no opening-price input from which to substitute an intraday return.
    assert row.rv>0 and row.observation_known


@pytest.mark.parametrize('value',[np.nan,0.,-1.,np.inf])
def test_bad_month_price_or_denominator_is_unknown_without_skip_or_budget(value):
    spy,vix,decisions,executions,_=fixture();spy.loc['2024-02-15']=value
    result=run(spy,vix,decisions,executions)
    assert not result.observation_known.iloc[0] and np.isnan(result.rv.iloc[0])
    assert np.isnan(result.variance_gap.iloc[0]) and np.isfinite(result.iv.iloc[0])
    assert 'invalid_spy' in result.reason.iloc[0] and result.observation_known.iloc[1:].all()


def test_missing_previous_month_close_invalidates_the_first_month_return():
    spy,vix,decisions,executions,_=fixture();spy.loc['2024-01-31']=np.nan
    row=run(spy,vix,decisions[:1],executions).iloc[0]
    assert not row.observation_known and np.isnan(row.rv)
    assert row.rv_session_count==19  # February2024 has20 sessions, first ratio is unknown.


def test_incomplete_source_month_remains_unknown_and_calendar_is_not_compressed():
    spy,vix,decisions,executions,_=fixture(start='2024-02-15')
    row=run(spy,vix,decisions[:1],executions).iloc[0]
    assert not row.observation_known and np.isnan(row.rv)
    assert row.reason.startswith('incomplete_spy_month_or_prior_close')


def test_complete_calendar_month_still_requires_its_previous_actual_close():
    spy,vix,_,executions,_=fixture(start='2024-01-02')
    row=run(spy,vix,pd.DatetimeIndex(['2024-01-31']),executions).iloc[0]
    assert not row.observation_known and np.isnan(row.rv)
    assert row.reason.startswith('incomplete_spy_month_or_prior_close')


@pytest.mark.parametrize('problem',['false_flag','missing_value','nullable_unknown'])
def test_exact_missing_month_end_vix_is_not_replaced_by_an_older_known_day(problem):
    spy,vix,decisions,executions,_=fixture()
    if problem=='false_flag': vix.loc[decisions[0],'observation_known']=False
    elif problem=='missing_value': vix.loc[decisions[0],'vix_close']=np.nan
    else:
        vix['observation_known']=vix.observation_known.astype('boolean')
        vix.loc[decisions[0],'observation_known']=pd.NA
    result=run(spy,vix,decisions,executions)
    assert not result.observation_known.iloc[0] and np.isnan(result.iv.iloc[0])
    assert np.isnan(result.variance_gap.iloc[0]) and np.isfinite(result.rv.iloc[0])
    assert result.observation_known.iloc[1:].all()


def test_nullable_known_boolean_flags_remain_valid():
    spy,vix,decisions,executions,_=fixture()
    original=run(spy,vix,decisions,executions)
    vix['observation_known']=vix.observation_known.astype('boolean')
    pd.testing.assert_frame_equal(original,run(spy,vix,decisions,executions),check_exact=True)


def test_dst_and_early_close_use_real_exchange_clocks():
    spy,vix,decisions,executions,_=fixture();result=run(spy,vix,decisions,executions)
    february,march,november=[result.iloc[i] for i in range(3)]
    assert february.vix_available_at==pd.Timestamp('2024-02-29T22:15Z')
    assert february.execution_at==pd.Timestamp('2024-03-01T14:30Z')
    assert march.vix_available_at==pd.Timestamp('2024-03-28T21:15Z')
    assert march.execution_at==pd.Timestamp('2024-04-01T13:30Z')
    assert november.spy_available_at==pd.Timestamp('2024-11-29T19:00Z')  # 13:00NY early close+1h.
    assert november.vix_available_at==pd.Timestamp('2024-11-29T22:15Z')
    assert november.joint_available_at==november.vix_available_at
    assert november.execution_at==pd.Timestamp('2024-12-02T14:30Z')


def test_future_bad_values_clocks_and_true_prefix_do_not_change_past_observations():
    spy,vix,decisions,executions,cal=fixture()
    past=decisions[:2];expected=run(spy,vix,past,executions)
    changed_spy,changed_vix=spy.copy(),vix.copy()
    changed_spy.loc['2024-04-01':]=np.nan
    changed_vix.loc['2024-04-01':,'vix_close']=np.inf
    changed_vix.loc['2024-04-01':,'observation_known']=False
    changed_vix.loc['2024-04-01':,'available_at']=pd.Timestamp('2099-01-01T00:00Z')
    pd.testing.assert_frame_equal(expected,run(changed_spy,changed_vix,past,executions),check_exact=True)
    cut=past[-1];end=cal.next_session(cut)
    prefix=run(spy.loc[:cut],vix.loc[:cut],past,executions[executions<=end])
    pd.testing.assert_frame_equal(expected,prefix,check_exact=True)


@pytest.mark.parametrize('problem',['price_axes','vix_duplicate_columns','missing_source_session',
    'aware_source','sparse_executions','non_month_end','duplicate_decisions','aware_decisions',
    'missing_next_execution','integer_flags','clock_tamper'])
def test_strict_axes_month_ends_execution_grid_boolean_and_native_clock(problem):
    spy,vix,decisions,executions,_=fixture()
    if problem=='price_axes': spy=spy.iloc[1:]
    elif problem=='vix_duplicate_columns': vix=pd.concat([vix,vix[['vix_close']]],axis=1)
    elif problem=='missing_source_session': spy=spy.drop(spy.index[5]);vix=vix.drop(vix.index[5])
    elif problem=='aware_source': spy.index=spy.index.tz_localize('UTC');vix.index=spy.index
    elif problem=='sparse_executions': executions=executions[::2]
    elif problem=='non_month_end': decisions=pd.DatetimeIndex(['2024-02-28'])
    elif problem=='duplicate_decisions': decisions=pd.DatetimeIndex([decisions[0],decisions[0]])
    elif problem=='aware_decisions': decisions=decisions.tz_localize('UTC')
    elif problem=='missing_next_execution': executions=executions[executions!='2024-03-01']
    elif problem=='integer_flags': vix['observation_known']=vix.observation_known.astype(int)
    else: vix.loc[decisions[0],'available_at']+=pd.Timedelta(minutes=1)
    with pytest.raises(ValueError): run(spy,vix,decisions,executions)
