"""Verify one isolated batch, preserving failures as UNKNOWN return evidence."""
import argparse
from pathlib import Path
import json
import os
import sys
import sqlite3
from common import HERE, ROOT, read, save, sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    manifest=read(out/'batch_manifest.json');prep=read(Path(manifest['prepared'])/'prepared.json')
    for p,d in {**prep['source_and_input_hashes'],**manifest['source_hashes'],**prep['markets']['US']['input_hashes']}.items():
        assert sha(p)==d,p
    info=prep['markets']['US'];assert sha(info['base_config'])==info['base_config_sha256'] and sha(info['bridge'])==info['bridge_sha256']
    assert len(info['calendars']['monthly']['decisions'])==24
    base=read(info['base_config']);assert len(base['codes'])==496
    first=read(HERE/'runtime/inputs_v1/prepared.json')
    assert info['input_hashes']==first['markets']['US']['input_hashes']
    assert info['calendars']==first['markets']['US']['calendars']
    assert info['bridge_sha256']==first['markets']['US']['bridge_sha256']
    first_cfg=read(first['markets']['US']['base_config'])
    assert {k:v for k,v in base.items() if k!='us_corporate_actions'}=={k:v for k,v in first_cfg.items() if k!='us_corporate_actions'}
    rows=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
    assert len(rows)==16
    db=sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    failed=[];completed=[]
    for row in rows:
        run=Path(row['run_dir']);receipt=read(run/'backtest_tool_receipt.json');state=read(run/'state.json')['status']
        bench=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall()
        assert db.execute('select status from artifacts where id=?',[row['artifact_id']]).fetchone()['status']=='disabled'
        if row['status']=='ok':
            assert state=='success' and len(bench)==1 and receipt['bench_record']['status']=='recorded'
            audit=next(a for a in audits if a['key']==row['key'])
            assert audit['complete'] and audit['selection_sessions']==24 and audit['max_nav_error']<1e-6 and audit['max_cash_error']<1e-6
            assert row['policy']=='benchmark', 'A completed strategy requires full new economic evaluation'
            if args.batch!='accounts_v1':
                old=next(a for a in read(HERE/'runtime/accounts_v1/accounts.json') if a['key']==row['key'])
                for name in ['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']:
                    assert (run/'artifacts'/name).read_bytes()==(Path(old['run_dir'])/'artifacts'/name).read_bytes(),name
            completed.append(audit)
        else:
            assert state=='failed' and not bench and receipt['bench_record']['status']=='skipped'
            error=next(s for s in reversed(receipt['stderr'].splitlines()) if 'UNRESOLVED_MATERIAL_ACTION:' in s)
            assert 'EARLY_CASH_DISTRIBUTION' in error
            failed.append({**row,'failure_reason':error,'return_evidence':'UNKNOWN','partial_prefix_is_not_performance':True})
    assert len(audits)==len(completed)==4 and len(failed)==12
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    for row in read(out/'factor_registration.json')['factors']:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason='Early source-intake diagnostics, incomplete native strategy accounts; no promotion'))
        assert result['status']=='ok'
    for row in rows:
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Preserve unresolved early source events and failed native accounts; do not use partial prefixes as returns'))
        assert result['status']=='ok'
    assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
    save(out/'verified.json',{'batch':args.batch,'attempts':len(rows),'completed_accounts':completed,'failed_accounts':failed,'actual_benches':db.execute('select count(*) from bench_history').fetchone()[0],'disabled_artifacts':db.execute('select count(*) from artifacts').fetchone()[0],'prices_scores_calendar_and_financial_parameters_unchanged':True,'SPY_financial_parity':True,'candidate_returns':'UNKNOWN','independent_oos':False,'production_eligible':False,'broader_goal_complete':False,'orders_submitted':0,'services_changed':0})
    print('BATCH_VERIFIED',args.batch,'completed',len(completed),'failed',len(failed),'all disabled',flush=True)

if __name__=='__main__':
    main()
