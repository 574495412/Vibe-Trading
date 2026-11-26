"""Bounded snapshot timing, current cohort and fixed-session label checks."""
from copy import deepcopy
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.alpha101_inputs import alpha101_snapshots,alpha101_unit_boundaries,SUPPORTED
from backtest.loaders.next_month_price_labels import session_horizon_price_returns
from src.factors.registry import Registry

@pytest.fixture(scope='module')
def reg():return Registry()

def data():
    cal=xcals.get_calendar('XNYS',start='2019-01-01',end='2023-01-01')
    index=cal.sessions_in_range('2020-01-02','2021-12-31');columns=[f'S{i}'for i in range(8)]
    rng=np.random.default_rng(219);c=pd.DataFrame(100*np.exp(rng.normal(.0005,.02,(len(index),8)).cumsum(axis=0)),index=index,columns=columns)
    ohlc=dict(close=c,open=c*.997,high=c*1.02,low=c*.99)
    volume=pd.DataFrame(rng.integers(1000,100000,(len(index),8)),index=index,columns=columns,dtype=float)
    boundaries=c.eq(0);dates=index[[250,255,260]];clocks=pd.Series([cal.session_close(d)+pd.Timedelta(minutes=5)for d in dates],index=dates)
    eligible=pd.DataFrame(True,index=dates,columns=columns)
    return dict(ohlc=ohlc,volume=volume,boundaries=boundaries,decision_clocks=clocks,eligible=eligible)

def test_native_registry_snapshots_match_current_complete_cohort(reg):
    d=data();r=alpha101_snapshots(**d,registry=reg)
    assert r['registry_calls']==9 and not r['registry_errors']
    for name in SUPPORTED:
        for day in d['decision_clocks'].index:
            prefix={k:v.loc[:day]for k,v in d['ohlc'].items()};prefix['volume']=d['volume'].loc[:day]
            pd.testing.assert_series_equal(r['scores'][name].loc[day],reg.compute(name,prefix).loc[day],check_exact=True)

def test_invalid_unit_stock_cannot_enter_valid_stocks_cross_section(reg):
    d=data();day=d['decision_clocks'].index[0];d['boundaries'].at[day,d['volume'].columns[-1]]=True
    r=alpha101_snapshots(**d,registry=reg);names=d['volume'].columns[:-1]
    prefix={k:v.loc[:day,names]for k,v in d['ohlc'].items()};prefix['volume']=d['volume'].loc[:day,names]
    expected=reg.compute('alpha101_060',prefix).loc[day]
    pd.testing.assert_series_equal(r['scores']['alpha101_060'].loc[day,names],expected,check_exact=True)
    assert pd.isna(r['scores']['alpha101_060'].at[day,d['volume'].columns[-1]])
    full={k:v.loc[:day]for k,v in d['ohlc'].items()};full['volume']=d['volume'].loc[:day]
    wrong=reg.compute('alpha101_060',full).loc[day,names]
    assert not np.allclose(expected,wrong)

def test_long_history_unit_boundary_uses_200_not_20_sessions(reg):
    d=data();day=d['decision_clocks'].index[0];position=d['volume'].index.get_loc(day)
    d['boundaries'].iloc[position-100,0]=True
    r=alpha101_snapshots(**d,registry=reg)
    assert not r['support']['alpha101_024'].at[day,'S0']
    assert r['support']['alpha101_023'].at[day,'S0']and r['support']['alpha101_060'].at[day,'S0']

def test_missing_volume_affects_only_its_declared_factor(reg):
    d=data();day=d['decision_clocks'].index[0];d['volume'].at[day,'S0']=np.nan
    r=alpha101_snapshots(**d,registry=reg)
    assert r['support']['alpha101_023'].at[day,'S0']and r['support']['alpha101_024'].at[day,'S0']
    assert not r['support']['alpha101_060'].at[day,'S0']

def test_observed_zero_volume_is_not_imputed_or_missing(reg):
    d=data();day=d['decision_clocks'].index[0];d['volume'].at[day,'S0']=0.
    assert alpha101_snapshots(**d,registry=reg)['support']['alpha101_060'].at[day,'S0']

def test_full_200_close_support_and_missing_ohlc_qualifications(reg):
    d=data();day=d['decision_clocks'].index[0];position=d['volume'].index.get_loc(day)
    d['ohlc']['close'].iloc[position-150,0]=np.nan
    d['ohlc']['high'].at[day,'S1']=d['ohlc']['close'].at[day,'S1']*.8
    r=alpha101_snapshots(**d,registry=reg)
    assert not r['support']['alpha101_024'].at[day,'S0']
    assert all(not r['support'][name].at[day,'S1']for name in SUPPORTED)

def test_future_values_and_actual_truncation_leave_past_snapshots_exact(reg):
    d=data();original=alpha101_snapshots(**d,registry=reg);cutoff=d['decision_clocks'].index[1]
    altered=deepcopy(d)
    for f in altered['ohlc'].values():f.loc[f.index>cutoff]*=17
    altered['volume'].loc[altered['volume'].index>cutoff]*=29
    altered['decision_clocks']=altered['decision_clocks'].loc[:cutoff];altered['eligible']=altered['eligible'].loc[:cutoff]
    changed=alpha101_snapshots(**altered,registry=reg)
    short=deepcopy(altered)
    short['ohlc']={k:f.loc[:cutoff]for k,f in d['ohlc'].items()}
    short['volume']=d['volume'].loc[:cutoff];short['boundaries']=d['boundaries'].loc[:cutoff]
    truncated=alpha101_snapshots(**short,registry=reg)
    for name in SUPPORTED:
        pd.testing.assert_frame_equal(original['scores'][name].loc[:cutoff],changed['scores'][name],check_exact=True)
        pd.testing.assert_frame_equal(original['scores'][name].loc[:cutoff],truncated['scores'][name],check_exact=True)

def test_incomplete_close_and_calendar_gaps_rejected(reg):
    d=data();d['decision_clocks'].iloc[0]=pd.Timestamp(d['decision_clocks'].iloc[0])-pd.Timedelta(minutes=10)
    with pytest.raises(ValueError,match='completed aware'):alpha101_snapshots(**d,registry=reg)
    d=data();day=d['volume'].index[100]
    d['ohlc']={k:f.drop(day)for k,f in d['ohlc'].items()};d['volume']=d['volume'].drop(day);d['boundaries']=d['boundaries'].drop(day)
    with pytest.raises(ValueError):alpha101_snapshots(**d,registry=reg)

def test_sourced_unit_event_identity_and_weekend_alignment():
    d=data();index=d['volume'].index;columns=d['volume'].columns
    out=alpha101_unit_boundaries(index,columns,[dict(symbol='S0',date='2020-01-04',source='cached_exact_event')])
    assert out.at[pd.Timestamp('2020-01-06'),'S0']and out.sum().sum()==1
    with pytest.raises(ValueError):alpha101_unit_boundaries(index,columns,[dict(symbol='wrong',date='2020-01-06',source='x')])

def test_fixed_five_session_labels_and_no_tail_or_gap_fill():
    d=data();c=d['ohlc']['close'];decisions=c.index[[250,255,len(c)-3]]
    r=session_horizon_price_returns(c,decisions,event_mask=d['boundaries'],horizon=5)
    assert r['returns'].iloc[0,0]==c.iloc[255,0]/c.iloc[250,0]-1
    assert r['returns'].iloc[2].isna().all()and r['windows'][2]['end']is None
    d['boundaries'].iloc[252,0]=True
    assert pd.isna(session_horizon_price_returns(c,decisions,event_mask=d['boundaries'],horizon=5)['returns'].iloc[0,0])
    broken=c.copy();broken.iloc[253,1]=np.nan
    assert pd.isna(session_horizon_price_returns(broken,decisions,event_mask=d['boundaries'],horizon=5)['returns'].iloc[0,1])

@pytest.mark.parametrize('horizon',[0,-1,True,2.5])
def test_invalid_horizon_rejected(horizon):
    d=data()
    with pytest.raises(ValueError):session_horizon_price_returns(d['ohlc']['close'],d['decision_clocks'].index,event_mask=d['boundaries'],horizon=horizon)
