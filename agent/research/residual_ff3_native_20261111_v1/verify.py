"""Read actual native state/benches; audit accounts and retire research records."""
import argparse,json,os,sqlite3,sys
from copy import deepcopy
from pathlib import Path
import pandas as pd
from common import HERE,ROOT,read,save,sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args();out=HERE/'runtime'/args.batch;manifest=read(out/'batch_manifest.json');prep_dir=Path(manifest['prepared']);prep=read(prep_dir/'prepared.json');assert sha(prep_dir/'prepared.json')==manifest['prepared_sha256'];item=prep['markets']['US'];protocol=read(out/'protocol.json')
    for p,h in {**prep['source_and_input_hashes'],**item['input_hashes'],**manifest['source_hashes']}.items():assert sha(p)==h,p
    for p,h in manifest['source_hashes'].items():assert sha(out/'owner_sources'/Path(p).relative_to(ROOT))==h
    assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
    assert len(item['calendars']['monthly']['decisions'])==33 and item['calendars']['monthly']['executions'][0]=='2024-01-02';cfg=read(item['base_config']);assert cfg['start_date']=='2023-03-31' and cfg['evaluation_start_date']=='2024-01-02' and len(cfg['codes'])==503
    rows=read(out/'accounts.json');completion=read(out/'completion.json');expected={(p,c,v) for p in manifest['selected_policies'] for c in manifest['selected_costs'] for v in manifest['selected_claims']};assert len(rows)==len(expected) and {(r['policy'],r['cost'],r['claim']) for r in rows}==expected
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'));sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from audit_cash import audit_account
    audits=[];failed=[];receipts=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            p=deepcopy(protocol);p['markets']['US'].update(protocol.get('policy_overrides',{}).get(row['policy'],{}));a=audit_account(row,item,p,db)
            assert db.execute('select status from artifacts where id=?',[row['artifact_id']]).fetchone()['status']=='disabled'
            if row['status']=='ok':
                assert a['selection_sessions']==33
                if 'us_known_mixed_merger_cash_contract' in str(cfg['us_corporate_actions']):
                    file=Path(row['run_dir'])/'artifacts/known_mixed_merger_cash_claims.json';claims=read(file) if file.exists() else []
                    for claim in claims:
                        assert claim['symbol']=='WRK.US' and claim['child']=='SW.US' and claim['cash_per_share']==5. and claim['stock_ratio']==1.
                        assert claim['principal_amount']==claim['parent_quantity']*5 and claim['modeled_child_quantity']==claim['parent_quantity']
                        assert claim['payment_date'] is None and claim['payment_status']=='unconfirmed' and claim['spendable_cash']==0 and not claim['broker_delivery_certified']
                        journal=read(Path(row['run_dir'])/'artifacts/cash_account_journal.json');tail=journal[-1]
                        # Other unpaid claims may coexist; the fixed component
                        # must remain part of unavailable capital through end.
                        assert tail['unavailable_claims']>=claim['principal_amount']-1e-8
                    a['known_mixed_merger_cash_claims']=claims
                audits.append(a)
            else:failed.append(a)
            result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Prespecified historical FF3 experiment; preserve accounting amendments and failures. No independent OOS or deployment qualification.'));assert result['status']=='ok';receipts.append(result)
        for f in read(out/'factor_registration.json')['factors']:
            result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Research-only FF3/controls, no predictive or account promotion'));assert result['status']=='ok';receipts.append(result)
        actual=db.execute('select count(*) from bench_history').fetchone()[0];assert actual==len(audits)==completion['tool_success'];assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        count=db.execute('select count(*) from artifacts').fetchone()[0]
    result=dict(batch=args.batch,attempts=len(rows),accounts=audits,failures=failed,actual_benches=actual,disabled_artifacts=count,all_complete=len(audits)==len(rows),maximum_nav_error=max([a['max_nav_error'] for a in audits],default=0),maximum_cash_error=max([a['max_cash_error'] for a in audits],default=0),target_cells_checked=sum(a['target_cells_checked'] for a in audits),fills_checked=sum(a['fill_count'] for a in audits),equity_rows_checked=sum(a['equity_rows'] for a in audits),independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0)
    save(out/'retirement_receipts.json',receipts);save(out/'verified.json',result);print('VERIFIED',args.batch,'benches',actual,'failed',len(failed),flush=True)

if __name__=='__main__':main()
