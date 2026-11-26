"""Read actual native state/benches; audit accounts and retire research records."""
import argparse,json,os,sqlite3,sys
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import pandas as pd
from common import HERE,ROOT,read,save,sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args();out=HERE/'runtime'/args.batch;manifest=read(out/'batch_manifest.json');prep_dir=Path(manifest['prepared']);prep=read(prep_dir/'prepared.json');assert sha(prep_dir/'prepared.json')==manifest['prepared_sha256'];item=prep['markets']['US'];protocol=read(out/'protocol.json')
    for p,h in {**prep['source_and_input_hashes'],**item['input_hashes'],**manifest['source_hashes']}.items():assert sha(p)==h,p
    for p,h in manifest['source_hashes'].items():assert sha(out/'owner_sources'/Path(p).relative_to(ROOT))==h
    assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
    assert len(item['calendars']['monthly']['decisions'])==42 and item['calendars']['monthly']['executions'][0]=='2023-04-03';cfg=read(item['base_config']);assert cfg['start_date']=='2023-03-31' and cfg['evaluation_start_date']=='2023-04-03' and len(cfg['codes'])==503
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
                assert a['selection_sessions']==42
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
                if any(e.get('us_stock_merger_cil_contract') for e in cfg['us_corporate_actions']):
                    artifacts=Path(row['run_dir'])/'artifacts'
                    path=artifacts/'stock_merger_cil_entitlements.json'
                    entitlements=read(path) if path.exists() else []
                    actions=read(artifacts/'corporate_action_journal.json')
                    assert entitlements==[e['stock_merger_entitlement'] for e in actions if 'stock_merger_entitlement' in e]
                    for claim in entitlements:
                        assert claim['symbol']=='CTRA.US' and claim['child']=='DVN.US'
                        assert claim['processing_date']==claim['legal_date']=='2026-05-07'
                        quantity=claim['parent_quantity']
                        assert type(quantity) is int and quantity>0
                        whole,remainder=divmod(7*quantity,10)
                        assert claim['whole_child_quantity']==whole
                        assert Fraction(claim['fractional_numerator'],claim['fractional_denominator'])==Fraction(remainder,10)
                        assert claim['actual_cash_amount'] is None and claim['payment_date'] is None
                        assert not claim['payment_verified'] and not claim['broker_delivery_certified']
                        assert claim['spendable_cash']==claim['interest_accrued']==0
                        assert claim['scenario']==row['claim']
                        journal=read(artifacts/'cash_account_journal.json')
                        assert journal[-1]['unavailable_claims']>=claim['scenario_mark']-1e-8
                        fills=[json.loads(line) for line in (artifacts/'fills.jsonl').read_text().splitlines() if line.strip()]
                        for fill in fills:
                            if fill['symbol']=='DVN.US':
                                assert fill['signed_quantity']==int(fill['signed_quantity'])
                    a['stock_merger_cil_entitlements']=entitlements
                audits.append(a)
            else:failed.append(a)
            result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Prespecified historical SIC peer momentum experiment; preserve accounting amendments and failures. No independent OOS or deployment qualification.'));assert result['status']=='ok';receipts.append(result)
        for f in read(out/'factor_registration.json')['factors']:
            result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Research-only SIC peer momentum/controls, no predictive or account promotion'));assert result['status']=='ok';receipts.append(result)
        actual=db.execute('select count(*) from bench_history').fetchone()[0];assert actual==len(audits)==completion['tool_success'];assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        count=db.execute('select count(*) from artifacts').fetchone()[0]
    result=dict(batch=args.batch,attempts=len(rows),accounts=audits,failures=failed,actual_benches=actual,disabled_artifacts=count,all_complete=len(audits)==len(rows),maximum_nav_error=max([a['max_nav_error'] for a in audits],default=0),maximum_cash_error=max([a['max_cash_error'] for a in audits],default=0),target_cells_checked=sum(a['target_cells_checked'] for a in audits),fills_checked=sum(a['fill_count'] for a in audits),equity_rows_checked=sum(a['equity_rows'] for a in audits),independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0)
    save(out/'retirement_receipts.json',receipts);save(out/'verified.json',result);print('VERIFIED',args.batch,'benches',actual,'failed',len(failed),flush=True)

if __name__=='__main__':main()
