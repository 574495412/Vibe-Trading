"""Reconcile actual native accounts/benches and retire failed research candidates."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out=HERE/'runtime/accounts_v1';manifest=read(out/'batch_manifest.json');prepdir=Path(manifest['prepared'])
    prep=read(prepdir/'prepared.json');assert sha(prepdir/'prepared.json')==manifest['prepared_sha256']
    protocol=read(out/'protocol.json');item=prep['markets']['HK']
    for file,digest in {**prep['source_and_input_hashes'],**item['input_hashes'],**manifest['source_hashes']}.items():assert sha(file)==digest,file
    for file,digest in manifest['source_hashes'].items():assert sha(out/'owner_sources'/Path(file).relative_to(ROOT))==digest
    rows=read(out/'accounts.json');completion=read(out/'completion.json')
    assert len(rows)==completion['attempts']==16
    expected={(p,c,v) for p in protocol['markets']['HK']['policies'] for c in protocol['costs'] for v in protocol['claim_scenarios']}
    assert {(r['policy'],r['cost'],r['claim']) for r in rows}==expected
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from audit_cash import audit_account
    accounts=[];failures=[];receipts=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            spec=deepcopy(protocol);spec['markets']['HK'].update(protocol['policy_overrides'].get(row['policy'],{}))
            result=audit_account(row,item,spec,db)
            if row['status']=='ok':
                assert result['selection_sessions']==69
                accounts.append(result)
            else:failures.append(result)
        actual=db.execute('select count(*) from bench_history').fetchone()[0]
        assert actual==len(accounts)==completion['tool_success']
    screens=read(HERE/'screen_summary.json')['results'];gates={}
    for candidate in ['momentum_roa','momentum_roa_investment']:
        required=['raw_roa',candidate]+(['raw_investment'] if candidate=='momentum_roa_investment' else [])
        prediction=[r for r in screens if r['factor'] in required]
        pred=all(r['result'].get('status')=='ok' and r['result']['ic_count']>=12 and r['result']['ic_mean']>.03 and r['result']['ir']>.5 and r['result']['ic_positive_ratio']>.55 for r in prediction)
        comparisons=[]
        for cost in protocol['costs']:
            for claim in protocol['claim_scenarios']:
                matches={name:next((a for a in accounts if a['policy']==name and a['cost']==cost and a['claim']==claim),None) for name in [candidate,'momentum','benchmark']}
                if not all(matches.values()):
                    comparisons.append(dict(cost=cost,claim=claim,status='UNKNOWN_incomplete_native_account',passed=None));continue
                a,m,b=(matches[k] for k in [candidate,'momentum','benchmark'])
                checks=dict(cagr_above_momentum=a['calendar_cagr']>m['calendar_cagr'],cagr_above_benchmark=a['calendar_cagr']>b['calendar_cagr'],max_drawdown_limit=a['max_drawdown']>=-.30,drawdown_no_worse_than_momentum=a['max_drawdown']>=m['max_drawdown'],replay_above_momentum=a['segments']['replay']['total_return']>m['segments']['replay']['total_return'],replay_above_benchmark=a['segments']['replay']['total_return']>b['segments']['replay']['total_return'])
                comparisons.append(dict(cost=cost,claim=claim,checks=checks,passed=all(checks.values())))
        economic=None if any(r['passed'] is None for r in comparisons) else all(r['passed'] for r in comparisons)
        assert not pred
        gates[candidate]=dict(predictive_gate=pred,economic_gate=economic,comparisons=comparisons,
                              prediction=prediction,joint_promotion=False,status='rejected_for_promotion',independent_oos=False)
    for row in rows:
        candidate=row['policy'] in gates
        reason=('Frozen HK annual quality research: predictive gate failed; economic gate='+str(gates[row['policy']]['economic_gate'])+'; no direction/weight rescue, retain all source and account evidence.' if candidate else 'Same-contract historical control only; no independent OOS/paper/live promotion.')
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected' if candidate else 'exploring',invalidation_notes=reason));assert result['status']=='ok';receipts.append(result)
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason));assert result['status']=='ok';receipts.append(result)
    for factor in read(out/'factor_registration.json')['factors']:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=factor['artifact_id'],reason='Isolated HK annual-input research; no factor/strategy promotion'));assert result['status']=='ok';receipts.append(result)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        count=db.execute('select count(*) from artifacts').fetchone()[0];assert count==19
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
    hypotheses=read(out/'hypotheses.json');assert sum(h['status']=='rejected' for h in hypotheses)==8
    save(out/'lifecycle_receipts.json',receipts);save(HERE/'gates.json',gates)
    save(out/'verified.json',dict(attempts=16,accounts=accounts,failures=failures,actual_benches=actual,
        all_complete=len(accounts)==16,disabled_artifacts=count,rejected_hypotheses=8,
        maximum_nav_error=max(a['max_nav_error'] for a in accounts),maximum_cash_error=max(a['max_cash_error'] for a in accounts),
        target_cells_checked=sum(a['target_cells_checked'] for a in accounts),fills_checked=sum(a['fill_count'] for a in accounts),
        equity_rows_checked=sum(a['equity_rows'] for a in accounts),independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0))
    print('VERIFIED',actual,'actual native benches;',len(failures),'unknown failures;19 artifacts disabled;8 candidates rejected',flush=True)


if __name__=='__main__':main()
