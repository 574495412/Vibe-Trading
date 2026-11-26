import json

import numpy as np
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from src.quantlib.systematic_momentum import source_momentum_inputs, buffered_momentum_targets


def state():
    return dict(equity=10000., available_cash=3000.,
                positions={'T080':dict(size=70., direction=1, leverage=1)},
                opens={f'T{k:03d}':100. for k in range(1, 101)})


def scores():
    return {f'T{k:03d}':float(k) for k in range(1, 101)}


def test_no_drift_rebalance_and_equal_free_slot_cash():
    book = state()
    target = buffered_momentum_targets(scores(), book, regime_ok=True)
    assert target['T080'] == .7
    assert len(target) == 10
    assert target['T100'] == pytest.approx(3000 / 9 / 10000)
    assert set(target) == {'T080'} | {f'T{k:03d}' for k in range(92, 101)}
    assert sum(target.values()) == pytest.approx(1.)
    assert book['positions']['T080']['size'] == 70


@pytest.mark.parametrize('regime', [False, None, np.nan])
def test_negative_or_unknown_regime_preserves_buffer_holding_but_never_buys(regime):
    assert buffered_momentum_targets(scores(), state(), regime_ok=regime) == {'T080':.7}


def test_negative_regime_still_exits_outside_buffer_and_missing_ranking():
    book = state(); book['positions']={'T050':dict(size=70., direction=1, leverage=1)}
    assert buffered_momentum_targets(scores(), book, regime_ok=False) == {}
    missing = scores();missing.pop('T050');missing['T101']=101.
    assert buffered_momentum_targets(missing, book, regime_ok=True).get('T050') is None


def test_thin_universe_skips_review_instead_of_liquidating():
    assert buffered_momentum_targets({'T050':1.}, state(), regime_ok=True) == {'T080':.7}


def test_settled_cash_and_minimum_order_no_immediate_sale_recycling():
    book = state();book['available_cash']=449.
    assert buffered_momentum_targets(scores(), book, regime_ok=True) == {'T080':.7}
    book['available_cash']=float('nan')
    with pytest.raises(ValueError, match='settled cash'):
        buffered_momentum_targets(scores(), book, regime_ok=True)


def test_ties_follow_source_quantile_membership_then_ticker_order():
    book=state(); book['positions']={};book['available_cash']=10000.
    target=buffered_momentum_targets(dict.fromkeys(scores(), 1.),book,regime_ok=True)
    assert set(target)=={f'T{k:03d}' for k in range(1,11)}


def test_momentum_uses126_endpoints_no_skip_and_future_prefix_is_exact():
    dates=pd.bdate_range('2021-01-01',periods=330)
    price=pd.DataFrame({'A.US':100*np.exp(np.arange(330)*.001)},index=dates)
    event=pd.DataFrame(False,index=dates,columns=price.columns)
    spy=pd.Series(100*np.exp(np.arange(330)*.0001),index=dates)
    score,regime=source_momentum_inputs(price,event,spy)
    assert score.iloc[:127].isna().all().all()
    assert score.iloc[127,0]==pytest.approx(price.iloc[127,0]/price.iloc[1,0]-1)
    altered=price.copy();altered.iloc[250:]*=100
    other,_=source_momentum_inputs(altered,event,spy)
    pd.testing.assert_frame_equal(score.iloc[:250],other.iloc[:250],check_exact=True)
    truncated,subregime=source_momentum_inputs(price.iloc[:250],event.iloc[:250],spy.iloc[:250])
    pd.testing.assert_frame_equal(score.iloc[:250],truncated,check_exact=True)
    pd.testing.assert_series_equal(regime.iloc[:250],subregime,check_exact=True)
    assert regime.iloc[:199].isna().all() and regime.iloc[199:].eq(True).all()


def test_nonordinary_units_unknown_until_window_no_longer_crosses_event():
    dates=pd.bdate_range('2021-01-01',periods=330)
    price=pd.DataFrame(100.,index=dates,columns=['A.US'])
    blocked=pd.DataFrame(False,index=dates,columns=price.columns);blocked.iloc[150]=True
    score,_=source_momentum_inputs(price,blocked,pd.Series(100.,index=dates))
    assert score.iloc[150:276].isna().all().all() and score.iloc[276,0]==0


def test_trace_is_detached_and_does_not_change_native_cash_fills(tmp_path):
    dates=pd.bdate_range('2026-09-01',periods=4)
    frame=pd.DataFrame({'open':100.,'high':110.,'low':90.,'close':[100.,103.,99.,101.]},index=dates)
    class Loader:
        def fetch(self,*args,**kwargs): return {'A.US':frame}
    class Signal:
        def generate(self,data):return {'A.US':pd.Series(.4,index=dates)}
        def select_rebalance_targets_from_state(self,scores,state,timestamp):
            target={'A.US':state['positions']['A.US']['size']*100/state['equity']} if state['positions'] else {'A.US':.4}
            state['positions'].clear();state['opens'].clear()
            return target
    config={'source':'local','codes':['A.US'],'initial_cash':1000,'position_adjustment':'rebalance',
            'us_whole_shares':True,'slippage_us':.001,'us_minimum_fee':1,
            'rebalance_mask':[str(d.date()) for d in dates[1:]]}
    for trace in [False,True]:
        out=tmp_path/str(trace)
        e=GlobalEquityEngine(dict(config,research_selector_state_trace=trace),market='us')
        e.run_backtest(e.config,Loader(),Signal(),out)
        if trace:
            saved=json.loads((out/'artifacts/selector_state_trace.json').read_text())
            assert len(saved)==3 and saved[1]['state']['positions']['A.US']['size']==3
            assert saved[1]['state']['opens']=={'A.US':100.}
        else:
            assert not (out/'artifacts/selector_state_trace.json').exists()
    for name in ['equity.csv','positions.csv','target_positions.csv','fills.jsonl']:
        assert (tmp_path/'False/artifacts'/name).read_bytes()==(tmp_path/'True/artifacts'/name).read_bytes()


def test_trace_option_rejects_truthy_strings():
    with pytest.raises(ValueError,match='must be boolean'):
        GlobalEquityEngine({'research_selector_state_trace':'true'})
