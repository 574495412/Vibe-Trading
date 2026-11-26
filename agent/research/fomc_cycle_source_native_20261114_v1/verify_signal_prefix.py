"""Actual native SignalEngine recomputations with future scores perturbed."""
from pathlib import Path
import copy,hashlib,importlib.util,json
import pandas as pd
import yaml

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'signal_prefix_verification.json').exists()
    row=next(r for r in read(HERE/'native_results.json')['accounts']if r['key']=='cycle_blend_standard')
    run=Path(row['run_dir']);spec=importlib.util.spec_from_file_location('actual_native_cycle_signal',run/'code/signal_engine.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    inputs=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']
    data={r['symbol']:pd.read_csv(r['path'],index_col=0,parse_dates=True)for r in inputs}
    actual=module.SignalEngine();generated=actual.generate(data)
    snapshots={r['timestamp'][:10]:r for r in read(run/'artifacts/selector_state_trace.json')}
    schedule=copy.deepcopy(module.SCHEDULE);monthly=copy.deepcopy(module.MONTHLY);records=[];cells=0
    for execution in ['2024-06-03','2025-08-01','2026-05-01']:
        decision=schedule[execution][0];cut=pd.Timestamp(decision);snapshot=snapshots[execution]
        expected=actual.select_rebalance_targets_from_state({},copy.deepcopy(snapshot['state']),pd.Timestamp(execution))
        assert expected==snapshot['selected']
        changed={s:f.copy()for s,f in data.items()};changed_rows=0
        for f in changed.values():
            mask=f.index>cut;changed_rows+=int(mask.sum());f.loc[mask,'score_monthly_baseline']=1e8+pd.Series(range(len(f)),index=f.index)[mask]
        mutated=module.SignalEngine();mg=mutated.generate(changed)
        assert mutated.select_rebalance_targets_from_state({},copy.deepcopy(snapshot['state']),pd.Timestamp(execution))==expected
        module.MONTHLY={e:v for e,v in monthly.items()if v[0]<=decision};module.SCHEDULE={e:v for e,v in schedule.items()if e<=execution}
        prefix=module.SignalEngine();pg=prefix.generate({s:f.loc[:cut].copy()for s,f in data.items()})
        assert prefix.select_rebalance_targets_from_state({},copy.deepcopy(snapshot['state']),pd.Timestamp(execution))==expected
        for s in data:
            left=generated[s].loc[:cut];pd.testing.assert_series_equal(left,mg[s].loc[:cut]);pd.testing.assert_series_equal(left,pg[s]);cells+=len(left)
        module.MONTHLY=monthly;module.SCHEDULE=schedule
        records.append(dict(execution=execution,decision=decision,actual_native_signal_generate_recomputations=2,future_source_score_rows_actually_changed=changed_rows,
            actual_funded_state_source='Native detached execution opens/positions;not alpha features',known_metadata_prefix='Remove future monthly decisions and future execution entries;keep current intent known at prior close',actual_selected_targets_exact=True))
    output=dict(actual_case_snapshots=3,actual_full_signal_generations=1,actual_perturbed_recomputations=3,actual_known_prefix_recomputations=3,
        past_signal_cells_compared=cells,source_signal_sha256=sha(run/'code/signal_engine.py'),records=records,
        all_dates_or_source_firstseen_certified=False,new_accounts=0,new_benches=0,new_FA=0,goal_complete=False)
    (HERE/'signal_prefix_verification.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('NATIVE_SIGNAL_PREFIX_VERIFIED',3,cells,flush=True)

if __name__=='__main__':main()
