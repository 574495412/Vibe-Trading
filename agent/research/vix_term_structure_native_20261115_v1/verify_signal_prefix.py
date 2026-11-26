"""Actual native SignalEngine future/current-close and source-prefix checks."""
from pathlib import Path
import copy,importlib.util,json,hashlib
import pandas as pd
import yaml
import exchange_calendars as xcals
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def load(run,name):
    spec=importlib.util.spec_from_file_location(name,run/'code/signal_engine.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def main():
    assert not(HERE/'signal_prefix_verification.json').exists()
    r=read(HERE/'native_results.json');account=next(x for x in r['accounts']if x['key']=='gate_adaptive_standard');assert account['complete']
    run=Path(account['run_dir']);bridge=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources'];data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True)for s in bridge}
    original=load(run,'source_term_original');engine=original.SignalEngine();signals=engine.generate(data)
    traces=read(run/'artifacts/selector_state_trace.json');chosen=[traces[0],traces[len(traces)//2],traces[-1]];cal=xcals.get_calendar('XNYS');cells=0;results=[]
    for n,trace in enumerate(chosen):
        day=pd.Timestamp(trace['timestamp']).normalize();cut=cal.previous_session(day);execution=str(day.date());state=trace['state']
        expected=engine.select_rebalance_targets_from_state({},copy.deepcopy(state),day);assert expected==trace['selected']
        changed={s:f.copy()for s,f in data.items()}
        for f in changed.values():f.loc[f.index>=day,'score_monthly_baseline']*=-17
        later=load(run,f'term_later_{n}');later_engine=later.SignalEngine();later_signals=later_engine.generate(changed)
        for symbol in signals:
            pd.testing.assert_series_equal(signals[symbol].loc[:cut],later_signals[symbol].loc[:cut],check_exact=True);cells+=signals[symbol].loc[:cut].size
        assert later_engine.select_rebalance_targets_from_state({},copy.deepcopy(state),day)==expected
        prefix=load(run,f'term_prefix_{n}');prefix.MONTHLY={e:v for e,v in prefix.MONTHLY.items()if e<=execution};prefix.SCHEDULE={e:v for e,v in prefix.SCHEDULE.items()if e<=execution}
        short={s:f.loc[:cut]for s,f in data.items()};prefix_engine=prefix.SignalEngine();prefix_signals=prefix_engine.generate(short)
        for symbol in signals:
            pd.testing.assert_series_equal(signals[symbol].loc[:cut],prefix_signals[symbol],check_exact=True);cells+=prefix_signals[symbol].size
        assert prefix_engine.select_rebalance_targets_from_state({},copy.deepcopy(state),day)==expected
        results.append(dict(execution=execution,known_stock_close=str(cut.date()),actual_funded_state_reused=True,changed_current_and_future_stock_scores=True,prefix_context_restricted=True,past_targets_exact=True,signal_sha256=sha(run/'code/signal_engine.py')))
    save(HERE/'signal_prefix_verification.json',dict(status='verified_actual_native_signal_prefix',actual_snapshot_checks=3,actual_perturbed_recomputations=3,actual_prefix_recomputations=3,past_signal_cells_compared=cells,snapshots=results,scope='Actual first/middle/lastgateAdaptiveStandard selector snapshots;not every possible state or historical sourcefirstseen',new_accounts=0,new_benches=0))
    print('ACTUAL_TERM_SIGNAL_PREFIX_VERIFIED',cells,flush=True)
if __name__=='__main__':main()
