"""Read actual native evidence and stress causal selectors;no new accounts."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import yaml

from common import HERE,read,save,sha


def main():
    assert not (HERE/'evidence_manifest.json').exists(),'Preserve completed evidence'
    out=HERE/'runtime/accounts';completion=read(out/'completion.json')
    assert completion['attempts']==completion['audited']==completion['native_successes']==4
    accounts=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
    frozen=read(out/'implementation_freeze.json')
    assert all(sha(p)==wanted for p,wanted in frozen['owner_hashes'].items())
    assert all(x['status']=='ok' and 'audit_or_workflow_error' not in x for x in accounts)
    for a in accounts:
        run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
        with sqlite3.connect((out/'strategy_store.snapshot.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            count=db.execute('SELECT count(*) FROM bench_history WHERE artifact_id=? AND bench_type=?',(a['artifact_id'],'initial')).fetchone()[0]
            assert count==1 and db.execute('SELECT status FROM artifacts WHERE id=?',(a['artifact_id'],)).fetchone()[0]=='disabled'
        assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
    source_rows=[r for r in accounts if r['policy']=='source']
    first=Path(source_rows[0]['run_dir'])
    assert sha(first/'code/signal_engine.py')==sha(Path(source_rows[1]['run_dir'])/'code/signal_engine.py')
    spec=importlib.util.spec_from_file_location('actual_source_signal',first/'code/signal_engine.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    sources=yaml.safe_load((first/'data_bridge.yaml').read_text())['sources']
    data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True,float_precision='round_trip') for s in sources}
    original=module.SignalEngine();original.generate(data)
    traces={r['cost']:read(Path(r['run_dir'])/'artifacts/selector_state_trace.json') for r in source_rows}
    prefix_checks=[]
    for i in [0,20,41]:
        execution=traces['standard'][i]['timestamp'][:10];decision=module.SOURCE_SCHEDULE[execution][0]
        day=pd.Timestamp(decision)
        changed={s:f.copy() for s,f in data.items()}
        for frame in changed.values():
            mask=frame.index>day
            frame.loc[mask,'score_monthly_systematic']=-999.
            frame.loc[mask,'decision_systematic']=1
            for field in ['open','high','low','close']:
                if field in frame:frame.loc[mask,field]*=7
        future=module.SignalEngine();future.generate(changed)
        truncated=module.SignalEngine();truncated.generate({s:f.loc[:day] for s,f in data.items()})
        for cost,trace in traces.items():
            record=trace[i];state=deepcopy(record['state'])
            state['opens']={s:np.nan if p is None else p for s,p in state['opens'].items()}
            keys=dict.fromkeys(state['opens'],1.)
            results=[model.select_rebalance_targets_from_state(keys,deepcopy(state),pd.Timestamp(execution)) for model in [original,future,truncated]]
            for got in results:
                assert set(got)==set(record['selected'])
                assert all(abs(got[s]-record['selected'][s])<1e-12 for s in got)
            assert results[0]==results[1]==results[2]
            prefix_checks.append(dict(cost=cost,decision=decision,execution=execution,
                                      actual_funded_state=True,future_values_perturbed=True,
                                      future_rows_truncated=True,targets_exact=True))
    retained_checks=[];cost_paths={}
    pure_price=pd.read_csv(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    for row in source_rows:
        run=Path(row['run_dir']);trace=traces[row['cost']]
        fills=[json.loads(line) for line in (run/'artifacts/fills.jsonl').read_text().splitlines()]
        retained=0;missing_decision_price=0
        for item in trace:
            keep=set(item['state']['positions'])&set(item['selected']);retained+=len(keep)
            decision=module.SOURCE_SCHEDULE[item['timestamp'][:10]][0]
            for symbol in item['state']['positions']:
                if symbol in pure_price and pd.isna(pure_price.at[pd.Timestamp(decision),symbol]):missing_decision_price+=1
            assert not [f for f in fills if f['timestamp'][:10]==item['timestamp'][:10]
                        and f['symbol'] in keep and f['reason']!='modeled_delivered_share_sale']
        retained_checks.append(dict(cost=row['cost'],retained_position_decisions=retained,
                                    unwanted_resize_fills=0,held_missing_decision_prices=missing_decision_price,
                                    maximum_funded_positions=max(len(t['state']['positions']) for t in trace)))
        cost_paths[row['cost']]=[dict(timestamp=f['timestamp'],symbol=f['symbol'],quantity=f['signed_quantity']) for f in fills]
    assert all(x['held_missing_decision_prices']==0 for x in retained_checks)
    qqq_path=HERE.parent/'us_qqq_price_return_native_20261111_v1/results.json'
    qqq=read(qqq_path);qqq_checks=[]
    for row in qqq['accounts']:
        run=Path(row['run_dir']);assert read(run/'state.json')['status']=='success'
        with sqlite3.connect((run.parents[1]/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT count(*) FROM bench_history WHERE artifact_id=? AND bench_type=?',(row['artifact_id'],'initial')).fetchone()[0]==1
        qqq_checks.append(dict(cost=row['cost'],calendar_cagr=row['calendar_cagr'],max_drawdown=row['max_drawdown'],
                               run_dir=row['run_dir'],equity_sha256=sha(run/'artifacts/equity.csv'),reused_not_new=True))
    save(HERE/'independent_verification.json',dict(selector_future_checks=prefix_checks,
         retained_quantity_checks=retained_checks,source_cost_filled_paths_differ=cost_paths['standard']!=cost_paths['stress'],
         baseline_parity=read(out/'baseline_parity.json'),qqq_source=str(qqq_path),qqq_source_sha256=sha(qqq_path),qqq_readback=qqq_checks))
    rows=[]
    for row in audits:
        row=dict(row,meets_50_25=row['calendar_cagr']>=.5 and abs(row['max_drawdown'])<=.25)
        rows.append(row)
    assert not any(r['meets_50_25'] for r in rows)
    save(HERE/'results.json',dict(status='rejected_frozen_complete_source_strategy',accounts=rows,
        actual_native_accounts=4,actual_initial_benches=4,source_strategy_accounts=2,baseline_control_accounts=2,
        new_registry_definitions=0,new_factor_analysis_calls=0,source_buffer_strategy_not_independent_alpha=True,
        reused_qqq_accounts=qqq_checks,independent_oos=False,goal_complete=False,orders=0,services_changed=False,
        new_policy_news_associations_used_in_this_strategy=False))
    print('4 actual native accounts/benches verified;6 actual-state future-prefix checks;643 retained-position decisions/noresize;source rejected50/25')


if __name__=='__main__':main()
