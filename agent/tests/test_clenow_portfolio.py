import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.clenow_inputs import clenow_weekly_calendar,clenow_completed_inputs
from src.quantlib.clenow_allocation import weekly_clenow_weights

def state():return dict(equity=10000.,available_cash=5000.,opens={'A':100.,'B':200.},positions={'A':dict(size=20.)})
def features():return {s:dict(above_ma100=True,max_abs_move90=.1,feature_close=100.,atr20=2.) for s in ['A','B','C','D','E']}

def test_market_gate_blocks_new_positions_and_increases_but_keeps_actual_holdings():
    f=features();scores={s:5-i for i,s in enumerate(f)}
    allowed=weekly_clenow_weights(scores,f,state(),entry_allowed=True);blocked=weekly_clenow_weights(scores,f,state(),entry_allowed=False)
    assert allowed=={'A':.05} and blocked=={'A':.05}
    s=state();s['positions']['A']['size']=1
    assert weekly_clenow_weights(scores,f,s,entry_allowed=False)=={'A':.01}
    s['positions']={};assert weekly_clenow_weights(scores,f,s,entry_allowed=False)=={}

def test_source_filters_apply_after_top_fraction_and_no_backfill_from_lower_ranks():
    f=features();scores={s:5-i for i,s in enumerate(f)};f['A']['max_abs_move90']=.15
    assert weekly_clenow_weights(scores,f,state(),entry_allowed=True)=={}
    f['A']['max_abs_move90']=.149;f['A']['above_ma100']=False
    assert weekly_clenow_weights(scores,f,state(),entry_allowed=True)=={}

def test_risk_weights_sequential_cap_and_tie_order():
    f=features()
    for v in f.values():v['atr20']=.05
    r=weekly_clenow_weights(dict.fromkeys(f,1.),f,state(),entry_allowed=True,top_fraction=1)
    assert r=={'A':1.} and sum(r.values())==1

def test_snapshot_is_read_only_and_cash_balance_is_not_a_shadow_wallet():
    import copy
    s=state();before=copy.deepcopy(s);r=weekly_clenow_weights({k:1. for k in features()},features(),s,entry_allowed=True)
    assert s==before and r=={'A':.05}


def test_holiday_calendar_uses_last_session_before_thursday_and_next_open():
    c=xcals.get_calendar('XNYS',start='2024-01-01',end='2025-01-01');idx=c.sessions_in_range('2024-06-10','2024-06-28');pairs=clenow_weekly_calendar(idx,idx[0],idx[-1])
    assert {'decision':'2024-06-18','execution':'2024-06-20'} in pairs
    assert {'decision':'2024-06-26','execution':'2024-06-27'} in pairs
    assert pairs[0]=={'decision':'2024-06-10','execution':'2024-06-11'}

def fixture():
    c=xcals.get_calendar('XNYS',start='2020-01-01',end='2022-01-01');idx=c.sessions_in_range('2020-01-02','2021-12-31');price=pd.DataFrame({'A':100+np.arange(len(idx))*.1,'B':200+np.arange(len(idx))*.2},index=idx)
    ohlc=dict(close=price,open=price,high=price+1,low=price-1);market=pd.Series(300+np.arange(len(idx))*.1,index=idx)
    return ohlc,price,market

def test_atr_simple_mean_and_exact_source_windows():
    o,p,m=fixture();result=clenow_completed_inputs(o,p,m);day=p.index[250]
    assert result['atr20'].loc[day,'A']==2.
    assert result['market_ma10'].loc[day]==pytest.approx(m.iloc[241:251].mean())
    assert result['market_ma200'].loc[day]==pytest.approx(m.iloc[51:251].mean())
    assert result['max_abs_move90'].loc[day,'A']==pytest.approx(p.A.pct_change(fill_method=None).iloc[161:251].abs().max())

def test_missing_session_and_future_price_mutation_are_causal():
    o,p,m=fixture();first=clenow_completed_inputs(o,p,m);pivot=p.index[260];changed={k:f.copy() for k,f in o.items()}
    for f in changed.values():f.loc[f.index>pivot]*=3
    cp=p.copy();cm=m.copy();cp.loc[cp.index>pivot]*=3;cm.loc[cm.index>pivot]*=3;other=clenow_completed_inputs(changed,cp,cm)
    for key in ['atr20','above_ma100','max_abs_move90','entry_allowed']:
        if isinstance(first[key],pd.DataFrame):pd.testing.assert_frame_equal(first[key].loc[:pivot],other[key].loc[:pivot],check_exact=True)
        else:pd.testing.assert_series_equal(first[key].loc[:pivot],other[key].loc[:pivot],check_exact=True)
    bad={k:f.drop(f.index[10]) for k,f in o.items()}
    with pytest.raises(ValueError):clenow_completed_inputs(bad,p.drop(p.index[10]),m.drop(m.index[10]))

def test_top_fraction_uses_declared_constituents_not_only_valid_scores():
    f={str(i):dict(above_ma100=True,max_abs_move90=.1,feature_close=100.,atr20=2.) for i in range(10)}
    scores={str(i):10-i if i<4 else float('nan') for i in range(10)}
    r=weekly_clenow_weights(scores,f,state(),entry_allowed=True)
    assert r=={'0':.05,'1':.05}


def test_weekly_selector_uses_exact_completed_rows_despite_stale_native_signal():
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location('clenow_study_signal',Path(__file__).parents[1]/'research/clenow_portfolio_native_20261112_v1/signal_engine.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.POLICY='weekly_source';module.WEEKLY_BY_EXECUTION={'2023-10-19':'2023-10-18'}
    module.SOURCE_SYMBOLS=['A','B','C','D','E','MISSING']
    frame=pd.DataFrame([dict(score_weekly_source=1.,above_ma100_weekly=1.,feature_close_weekly=100.,atr20_weekly=2.,max_move90_weekly=.1,market_entry_weekly=1.)],index=pd.to_datetime(['2023-10-18']))
    engine=module.SignalEngine();engine.data={s:frame.copy() for s in module.SOURCE_SYMBOLS};engine.data['MISSING']=frame.iloc[:0]
    scores={'A':1.,'B':.8,'C':.6,'D':.4,'E':.2,'MISSING':0.}
    assert engine.select_rebalance_targets_from_state(scores,state(),pd.Timestamp('2023-10-19'))=={'A':.05}
    scores['MISSING']=.9
    assert engine.select_rebalance_targets_from_state(scores,state(),pd.Timestamp('2023-10-19'))=={'A':.05}
    engine.data['A'].loc[:,'score_weekly_source']=float('nan')
    assert engine.select_rebalance_targets_from_state(scores,state(),pd.Timestamp('2023-10-19'))=={'B':.05}
