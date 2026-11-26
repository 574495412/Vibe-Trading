"""Retire actual isolated preflight records without treating failures as returns."""
import argparse,json,os,sqlite3,sys
from pathlib import Path
from common import HERE,ROOT,read,save,sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args();out=HERE/'runtime'/args.batch;manifest=read(out/'batch_manifest.json');rows=read(out/'accounts.json');assert len(rows)==5
    for path,digest in manifest['source_hashes'].items():assert sha(path)==digest and sha(out/'owner_sources'/Path(path).relative_to(ROOT))==digest
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'));sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    receipts=[];complete=[];failed=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            run=Path(row['run_dir']);state=read(run/'state.json')['status'];receipt=read(run/'backtest_tool_receipt.json');benches=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall()
            if row['status']=='ok':
                assert state=='success' and receipt['bench_record']['status']=='recorded' and len(benches)==1
                audit=next(a for a in read(out/'per_account_audits.json') if a['key']==row['key']);assert audit['complete'] and audit['max_nav_error']<1e-6 and audit['max_cash_error']<1e-6;complete.append(audit)
            else:assert state=='failed' and receipt['bench_record']['status']=='skipped' and len(benches)==0;failed.append(dict(key=row['key'],returns='UNKNOWN',receipt_path=str(run/'backtest_tool_receipt.json')))
            result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Preserve preflight before mixed-cash accounting extension; data-loading failures and conditional accounts are not final research results'));assert result['status']=='ok';receipts.append(result)
        for record in read(out/'factor_registration.json')['factors']:
            result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=record['artifact_id'],reason='Preflight only; no promotion or paper/live authorization'));assert result['status']=='ok';receipts.append(result)
        assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        count=db.execute('select count(*) from bench_history').fetchone()[0];assert count==len(complete)
    save(out/'retirement_receipts.json',receipts);save(out/'verified_preflight.json',dict(attempts=5,completed=complete,failed=failed,actual_benches=count,all_artifacts_disabled=True,owner_sources_archived=True))
    print('RETIRED',args.batch,'benches',count,'failed',len(failed),flush=True)

if __name__=='__main__':main()
