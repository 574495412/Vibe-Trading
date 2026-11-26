"""Source-window, endpoint-only probabilities and strict numerical admission."""
from types import SimpleNamespace
import copy
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.quantlib import markov_regime as owner
from backtest.loaders import markov_regime_inputs as loader


def closes():
    days=xcals.get_calendar('XNYS',start='2019-01-01',end='2024-12-31').sessions_in_range('2019-01-02','2024-12-31')[:756]
    rng=np.random.default_rng(2811);state=0;values=[]
    for i in range(755):
        if rng.random()<.04:state=1-state
        values.append(rng.normal(.0007 if state==0 else-.001,.006 if state==0 else .025))
    return pd.Series(100*np.cumprod(np.r_[1.,1+np.array(values)]),index=days)


def fitted(**changes):
    values=dict(params=pd.Series([.98,.05,.001,-.001,.00004,.0006],index=owner.PARAMETERS),
        filtered_marginal_probabilities=np.array([[.8,.2]]),smoothed_marginal_probabilities=np.array([[.8,.2]]),
        mle_retvals=dict(converged=True,fcalls=10),llf=123.)
    return SimpleNamespace(**{**values,**changes})


def mock_model(monkeypatch,result):
    class Model:
        def __init__(self,data,**kw):
            assert len(data)==755 and kw==dict(k_regimes=2,switching_variance=True)
        def fit(self,**kw):
            assert kw==dict(maxiter=1000,disp=False)
            return result
    monkeypatch.setattr(owner,'MarkovRegression',Model)


def test_actual_synthetic_fit_has_ordered_variances_and_endpoint_smoothing_filtering():
    result=owner.markov_endpoint(closes())
    assert result['converged'] and result['closes']==756 and result['return_observations']==755
    assert 0<result['parameters']['sigma2[0]']<result['parameters']['sigma2[1]']
    np.testing.assert_allclose(result['filtered_last'],result['smoothed_last'],rtol=0,atol=1e-10)


@pytest.mark.parametrize('problem',['short','zero','infinite','duplicate','timezone'])
def test_bad_price_windows_rejected_before_fit(problem):
    x=closes()
    if problem=='short':x=x.iloc[1:]
    elif problem=='zero':x.iloc[0]=0
    elif problem=='infinite':x.iloc[3]=np.inf
    elif problem=='duplicate':x.index=pd.DatetimeIndex([x.index[0]]*756)
    else:x.index=x.index.tz_localize('UTC')
    with pytest.raises(ValueError):owner.markov_endpoint(x)


@pytest.mark.parametrize('change,match',[
    (dict(mle_retvals=dict(converged=False)),'NOT_CONVERGED'),
    (dict(llf=np.nan),'NONFINITE'),
    (dict(filtered_marginal_probabilities=np.array([[-.1,1.1]])),'POSTERIOR'),
    (dict(smoothed_marginal_probabilities=np.array([[.1,.9]])),'Endpoint'),
])
def test_numerical_unknowns_not_defaulted_to_cash(monkeypatch,change,match):
    mock_model(monkeypatch,fitted(**change))
    with pytest.raises(ValueError,match=match):owner.markov_endpoint(closes())


def test_state0_variance_order_is_validated_not_relabelled(monkeypatch):
    x=fitted();x.params['sigma2[0]']=.001;mock_model(monkeypatch,x)
    with pytest.raises(ValueError,match='STATE0'):owner.markov_endpoint(closes())


def test_literal_source_argmax_tie_selects_state0(monkeypatch):
    mock_model(monkeypatch,fitted(filtered_marginal_probabilities=np.array([[.5,.5]]),smoothed_marginal_probabilities=np.array([[.5,.5]])))
    assert owner.markov_endpoint(closes())['risk_on'] is True


@pytest.mark.parametrize('excess,valid',[(np.finfo(float).eps,True),(1e-7,False)])
def test_posterior_range_uses_same_numerical_tolerance_as_normalization(monkeypatch,excess,valid):
    probability=np.array([[0.,1+excess]])
    mock_model(monkeypatch,fitted(filtered_marginal_probabilities=probability,smoothed_marginal_probabilities=probability))
    if valid:
        result=owner.markov_endpoint(closes())
        assert result['risk_on'] is False and result['filtered_last'][1]>1
        assert result['posterior_range_roundoff']==excess
    else:
        with pytest.raises(ValueError,match='POSTERIOR'):owner.markov_endpoint(closes())


def payload():
    series=closes();timestamps=[int(d.tz_localize('America/New_York').replace(hour=9,minute=30).timestamp())for d in series.index]
    values=series.to_list();quote={k:values.copy()for k in ['open','high','low','close']};quote['volume']=[100000.]*len(values)
    return dict(chart=dict(result=[dict(meta=dict(symbol='SPY',currency='USD',instrumentType='ETF'),timestamp=timestamps,
        indicators=dict(quote=[quote],adjclose=[dict(adjclose=values.copy())]))],error=None))


def test_source_adjusted_prefix_ignores_future_bad_values():
    p=payload();result=p['chart']['result'][0];last=pd.Timestamp(result['timestamp'][-1],unit='s',tz='UTC').tz_convert('America/New_York').tz_localize(None).normalize()
    expected=loader.markov_adjusted_spy_source(p,source_sha256='a'*64,end_session=last)['close']
    result['timestamp'].append(result['timestamp'][-1]+86400)
    for part in [result['indicators']['quote'][0],result['indicators']['adjclose'][0]]:
        for array in part.values():array.append(None)
    observed=loader.markov_adjusted_spy_source(p,source_sha256='b'*64,end_session=last)['close']
    pd.testing.assert_series_equal(expected,observed,check_exact=True)


@pytest.mark.parametrize('problem',['identity','missing_adjustment','bad_adjustment','gap'])
def test_source_identity_adjustment_and_calendar_contract(problem):
    p=payload();r=p['chart']['result'][0]
    if problem=='identity':r['meta']['symbol']='QQQ'
    elif problem=='missing_adjustment':del r['indicators']['adjclose']
    elif problem=='bad_adjustment':r['indicators']['adjclose'][0]['adjclose'][0]=None
    else:
        r['timestamp'].pop(15)
        for part in [r['indicators']['quote'][0],r['indicators']['adjclose'][0]]:
            for array in part.values():array.pop(15)
    with pytest.raises(ValueError):loader.markov_adjusted_spy_source(p,source_sha256='a'*64,end_session=closes().index[-1])


def test_open_binding_uses_exact_previous_completed_session_and_full_window(monkeypatch):
    x=closes();cal=xcals.get_calendar('XNYS');day=cal.next_session(x.index[-1]);seen=[]
    def endpoint(window):
        seen.append(window.copy());return dict(risk_on=True)
    monkeypatch.setattr(loader,'markov_endpoint',endpoint)
    rows=loader.markov_regimes_at_open(x,pd.DatetimeIndex([day]))
    assert seen[0].index[-1]==x.index[-1] and len(seen[0])==756
    assert pd.Timestamp(rows[0]['available_at'])<cal.session_open(day)
    with pytest.raises(ValueError,match='Complete source'):
        loader.markov_regimes_at_open(x.drop(x.index[100]),pd.DatetimeIndex([day]))


def test_single_open_with_future_source_tail_validates_only_known_prefix(monkeypatch):
    x=closes();cal=xcals.get_calendar('XNYS');day=cal.next_session(x.index[-1]);later=cal.next_session(day)
    future=pd.concat([x,pd.Series([np.nan,np.nan],index=pd.DatetimeIndex([day,later]))])
    seen=[]
    def endpoint(window):
        seen.append(window.copy());return dict(risk_on=True)
    monkeypatch.setattr(loader,'markov_endpoint',endpoint)
    loader.markov_regimes_at_open(future,pd.DatetimeIndex([day]))
    pd.testing.assert_series_equal(seen[0],x,check_exact=True,check_freq=False)
