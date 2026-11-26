import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from src.quantlib.policy_response import fit_policy_response_betas
from backtest.loaders.usmpd_beta_inputs import policy_response_beta_inputs
from src.factors.registry import Registry


def fixture():
    cal=xcals.get_calendar('XNYS',start='2024-01-01',end='2024-03-01')
    dates=cal.sessions_in_range('2024-01-02','2024-02-29')
    event_days=pd.DatetimeIndex(['2024-01-05','2024-01-12','2024-01-19','2024-01-26','2024-02-02'])
    x=np.array([-.1,.2,.05,.3,.1])
    rates=pd.DataFrame(0.,index=dates,columns=['A','B','C'])
    for day,shock in zip(event_days,x):rates.loc[day]=np.array([.01,-.01,.005])+shock*np.array([2.,-.5,1.])
    close=100*np.exp(rates.cumsum());market=pd.Series(100.,index=dates)
    rows=[]
    for day,shock in zip(event_days,x):
        event=day.tz_localize('America/New_York')+pd.Timedelta(hours=14)
        end=event+pd.Timedelta(minutes=90);available=end+pd.Timedelta(hours=1)
        rows.append(dict(event_id=str(day.date()),event_kind='Monetary Events',instrument='ED4',event_at=event,
            window_start_at=event-pd.Timedelta(minutes=10),window_end_at=end,modeled_available_at=available,
            captured_available_at=pd.Timestamp('2026-11-14T00:00:00Z'),value=shock,value_known=True,unit='percentage_points'))
    decisions=cal.schedule.close.reindex(pd.DatetimeIndex(['2024-01-26','2024-02-05']))
    return close,market,close.notna()&False,pd.DataFrame(rows),decisions


def inputs(values=None,**kw):
    return policy_response_beta_inputs(*(fixture()if values is None else values),lookback_events=3,min_observations=3,
        counterfactual_event_clock=True,**kw)


def test_OLS_intercepts_units_and_joint_missing_rows_match_independent_solve():
    x=np.array([-.1,.2,.05,.3,.1]);y=pd.DataFrame(dict(A=.01+2*x,B=-.01-.5*x,C=.005+x))
    y.loc[1,'B']=np.nan
    fit=fit_policy_response_betas(x,y,min_observations=3)
    for col in y:
        known=np.isfinite(x)&y[col].notna().to_numpy()
        independent=np.linalg.lstsq(np.column_stack([np.ones(known.sum()),x[known]]),y.loc[known,col],rcond=None)[0]
        assert fit.loc[col,'n']==known.sum()
        assert fit.loc[col,'intercept']==pytest.approx(independent[0],abs=1e-14)
        assert fit.loc[col,'beta']==pytest.approx(independent[1],abs=1e-14)


@pytest.mark.parametrize('x',[np.zeros(5),np.full(5,.01),np.array([np.nan]*5),np.array([np.nan,np.nan,np.nan,0.,.1])])
def test_degenerate_or_insufficient_samples_are_unknown(x):
    fit=fit_policy_response_betas(x,pd.DataFrame({'A':np.arange(5.)}),min_observations=3)
    assert pd.isna(fit.loc['A','beta']) and pd.isna(fit.loc['A','intercept'])


def test_latest_response_excluded_and_exact_fixed_prior_window():
    result=inputs();last=result['history'][-1]
    assert last['latest_event_id']=='2024-02-02'
    assert last['fixed_source_window_ids']==['2024-01-12','2024-01-19','2024-01-26']
    assert last['training_event_ids']==last['fixed_source_window_ids']
    np.testing.assert_allclose(result['panel']['beta'].iloc[-1],[2.,-.5,1.],atol=1e-13)
    values=list(fixture());values[0].loc['2024-02-02':]*=100
    changed=inputs(values)
    pd.testing.assert_frame_equal(result['panel']['beta'],changed['panel']['beta'],check_exact=True)


def test_missing_or_nonordinary_prior_return_does_not_seek_older_meeting():
    values=list(fixture());values[2].loc['2024-01-19','A']=True
    result=inputs(values)
    assert result['panel']['n'].iloc[-1]['A']==2
    assert pd.isna(result['panel']['beta'].iloc[-1]['A'])
    assert result['panel']['beta'].iloc[-1]['B']==pytest.approx(-.5)
    assert result['history'][-1]['fixed_source_window_ids']==['2024-01-12','2024-01-19','2024-01-26']


def test_missing_latest_policy_never_falls_back_but_zero_is_observed():
    values=list(fixture());values[3].loc[4,'value']=np.nan;values[3].loc[4,'value_known']=False
    result=inputs(values)
    assert result['history'][-1]['latest_event_id']=='2024-02-02'
    assert result['history'][-1]['status']=='unknown_latest_raw_ED4'
    assert result['panel']['beta'].iloc[-1].isna().all()
    values=list(fixture());values[3].loc[4,'value']=0.
    result=inputs(values)
    assert result['panel']['latest_shock'].iloc[-1].eq(0).all()
    assert result['panel']['beta'].iloc[-1].notna().all()


def test_event_day_close_cannot_use_after_close_combined_window():
    result=inputs()
    assert result['history'][0]['latest_event_id']=='2024-01-19'
    assert result['history'][0]['joint_stock_max']==2


def test_actual_capture_default_prevents_retroactive_historical_fit():
    result=policy_response_beta_inputs(*fixture(),lookback_events=3,min_observations=3)
    assert result['panel']['beta'].isna().all().all()
    assert all(r['status']=='unknown_no_visible_event'for r in result['history'])


def test_future_source_price_changes_and_real_truncation_leave_past_exact():
    values=list(fixture());original=inputs(values)
    cutoff=pd.Timestamp('2024-01-26');values[0].loc[values[0].index>cutoff]*=17
    values[3].loc[values[3].event_at.dt.tz_localize(None).dt.normalize()>cutoff,'value']=-999.
    changed=inputs(values)
    for k in original['panel']:pd.testing.assert_frame_equal(original['panel'][k].iloc[:1],changed['panel'][k].iloc[:1],check_exact=True)
    raw=fixture();short=policy_response_beta_inputs(raw[0].loc[:cutoff],raw[1].loc[:cutoff],raw[2].loc[:cutoff],
        raw[3][raw[3].event_at<=raw[4].iloc[0]],raw[4].iloc[:1],lookback_events=3,min_observations=3,counterfactual_event_clock=True)
    for k in original['panel']:pd.testing.assert_frame_equal(original['panel'][k].iloc[:1],short['panel'][k],check_exact=True)


def test_generic_native_registry_multiplication_keeps_frozen_policy_direction():
    index=pd.DatetimeIndex(['2024-02-05']);beta=pd.DataFrame([[2.,-.5,1.]],index=index,columns=['A','B','C'])
    characteristic=beta.rank(axis=1,pct=True)-.5
    state=beta*0+.1
    score=Registry().compute('core_macro_state_interaction',dict(close=beta*0+100.,ranked_stock_characteristic=characteristic,admitted_macro_state=state))
    assert score.loc[index[0]].idxmax()=='A'
    flipped=Registry().compute('core_macro_state_interaction',dict(close=beta*0+100.,ranked_stock_characteristic=characteristic,admitted_macro_state=-state))
    assert flipped.loc[index[0]].idxmax()=='B'


@pytest.mark.parametrize('kind',['gap','flag_unknown','wrong_close','wrong_unit','duplicate_event','invalid_window'])
def test_input_contract_rejects_ambiguous_axes_and_clocks(kind):
    values=list(fixture())
    if kind=='gap':
        day=values[0].index[5];values[0]=values[0].drop(day);values[1]=values[1].drop(day);values[2]=values[2].drop(day)
    elif kind=='flag_unknown':values[2]=values[2].astype(float)
    elif kind=='wrong_close':values[4]=values[4]-pd.Timedelta(minutes=1)
    elif kind=='wrong_unit':values[3]['unit']='basis_points'
    elif kind=='duplicate_event':values[3]=pd.concat([values[3],values[3].iloc[[0]]])
    else:
        with pytest.raises(ValueError):policy_response_beta_inputs(*values,lookback_events=2,min_observations=3)
        return
    with pytest.raises(ValueError):inputs(values)
