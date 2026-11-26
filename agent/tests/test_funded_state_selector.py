"""Native execution state is detached, funded and limited to the observed open."""
import pandas as pd
from backtest.engines.global_equity import GlobalEquityEngine


def test_selector_receives_real_fills_without_future_closes_or_mutable_positions(tmp_path):
    dates = pd.bdate_range('2026-09-01', periods=4)
    frame = pd.DataFrame({'open':100., 'high':110., 'low':90., 'close':[100.,103.,99.,101.], 'volume':10000}, index=dates)
    calls=[]
    class Loader:
        def fetch(self,*args,**kwargs): return {'A.US':frame}
    class Signal:
        def generate(self,data):return {'A.US':pd.Series(.4,index=dates)}
        def select_rebalance_targets_from_state(self,scores,state,timestamp):
            calls.append((timestamp,dict(scores),{s:dict(p) for s,p in state['positions'].items()}))
            assert set(state)=={'equity','available_cash','initial_cash','opens','positions'}
            assert state['opens']=={'A.US':100.}
            positions=state['positions'];target={'A.US':positions['A.US']['size']*100/state['equity']} if positions else {'A.US':.4}
            state['positions'].clear();state['opens']['A.US']=-1
            return target
    cfg={'source':'local','codes':['A.US'],'initial_cash':1000,'position_adjustment':'rebalance',
         'us_whole_shares':True,'slippage_us':0,'us_minimum_fee':1,'rebalance_mask':[str(d.date()) for d in dates[1:]]}
    e=GlobalEquityEngine(cfg,market='us');e.run_backtest(cfg,Loader(),Signal(),tmp_path)
    assert calls[0][2]=={}
    assert calls[1][2]['A.US']['size']==4
    assert calls[2][2]['A.US']['size']==4
    assert sum(f.action=='open' for f in e.fill_records)==1
    assert frame.open.eq(100).all()
