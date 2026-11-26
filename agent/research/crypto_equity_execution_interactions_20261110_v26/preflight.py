"""Generated signal prefix and native opening-plan information-boundary checks."""
from dataclasses import asdict
import importlib.util
import sys
import pandas as pd
from common import HERE,ROOT,read,save,sha
p=read(HERE/'protocol.json')
for f,d in {**p['protected_hashes'],**p['source_hashes'],**p['input_hashes']}.items(): assert sha(f)==d,f
inputs={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in p['cases'][0]['bridge']['sources']}
cut=pd.Timestamp('2024-07-02');rows=[]
assert all(cut in frame.index for frame in inputs.values())
for method in ['adx_feasible','adx_feasible_buffer']:
    path=HERE/'signals'/(method+'.py');spec=importlib.util.spec_from_file_location('generated_'+method,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    a=mod.SignalEngine();full=a.generate(inputs);b=mod.SignalEngine();short=b.generate({s:f.loc[:cut] for s,f in inputs.items()})
    changed={s:f.copy() for s,f in inputs.items()}
    for f in changed.values():
        f.loc[f.index>cut,'riskadj_score']*=-7;f.loc[f.index>cut,'entry_adx14']=0
    c=mod.SignalEngine();future=c.generate(changed)
    for s in full:
        pd.testing.assert_series_equal(full[s].loc[:cut],short[s],check_exact=True)
        pd.testing.assert_series_equal(full[s].loc[:cut],future[s].loc[:cut],check_exact=True)
        pd.testing.assert_series_equal(a._entry_quality[s].loc[:cut],b._entry_quality[s],check_exact=True)
        pd.testing.assert_series_equal(a._entry_quality[s].loc[:cut],c._entry_quality[s].loc[:cut],check_exact=True)
    rows.append({'method':method,'symbols':len(inputs),'historical_truncation_exact':True,'future_factor_perturbation_prefix_exact':True,'ADX_gate_enabled':True,'source_sha256':sha(path)})
sys.path.insert(0,str(ROOT/'agent'))
from backtest.engines.global_equity import GlobalEquityEngine
engine=GlobalEquityEngine(p['cases'][0]['config'],market='hk');plans=[]
for symbol,f in inputs.items():
    current=f.copy();current.loc[cut,['close','high','low']]*=9
    future=f.copy();future.loc[future.index>cut,['open','high','low','close','volume']]*=9
    def plan(frame):
        x=engine._plan_open_order(symbol,.8/3,frame,cut,100000.,observe=False,require_positive_price=True)
        return asdict(x) if x is not None else None
    base=plan(f);assert base==plan(current)==plan(future)
    plans.append({'symbol':symbol,'native_current_open_plan':base,'current_close_and_future_prices_do_not_change_plan':True})
assert any(row['native_current_open_plan'] is not None for row in plans)
assert not engine.positions and engine.capital==engine.initial_capital
save(HERE/'preflight.json',{'generated_signals':rows,'native_open_plan_information_checks':plans,'new_account_outcomes_seen':0,
    'plans_are_not_orders_or_backtests':True,'current_execution_open_is_used_explicitly':True,'prior_close_only_selection_claim':False})
print('PREFLIGHT2 fixed signals/11symbols and11native opening plans;0account outcomes')
