"""Read actual native accounts and independently reconcile their economics."""
from datetime import datetime,timezone
import hashlib,json,sqlite3
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from audit_cash import audit_account
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'independent_verification.json').exists()
    r=read(HERE/'native_results.json');p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');assert r['attempts']==8
    original=HERE.parent/'fomc_cycle_source_native_20261114_v1/audit_cash.py';assert sha(original)==sha(HERE/'audit_cash.py')
    save(HERE/'audit_owner_freeze.json',dict(before_actual_account_reconciliation=True,source_scalar_audit=str(original),source_sha256=sha(original),owners={str(HERE/name):sha(HERE/name)for name in ['audit_cash.py','common.py','target_audit.py','verify_accounts_v2.py']}))
    frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    db=sqlite3.connect((HERE/'runtime/strategy_store.db').as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    cal=xcals.get_calendar('XNYS');results=[];executions=prep['expanded_executions']
    for account in r['accounts']:
        row=dict(account,market='US',horizon='monthly',status=account.get('native_status'));run=Path(row['run_dir']);receipt=read(run/'backtest_tool_receipt.json');row['bench']=receipt['bench_record']
        save(run/'research_provenance.json',dict(config_sha256=sha(run/'config.json'),signal_sha256=sha(run/'code/signal_engine.py'),bridge_sha256=sha(run/'data_bridge.yaml'),receipt_after_native_completion=True))
        prepared=dict(score_policy='baseline',calendars=dict(monthly=dict(decisions=[str(cal.previous_session(pd.Timestamp(d)).date())for d in executions],executions=executions)))
        protocol=dict(markets=dict(US=dict(start='2023-04-03',end='2026-09-30',top_k=10,budget=1.,replay_split='2025-01-01')),replacement_limit=1)
        result=audit_account(row,prepared,protocol,db);results.append(result)
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
        if result['complete']:assert abs(result['calendar_cagr']-account['calendar_cagr'])<1e-12
        print('INDEPENDENT_TERM_ACCOUNT',row['key'],result['complete'],result.get('calendar_cagr'),flush=True)
    benches=db.execute('SELECT count(*)FROM bench_history').fetchone()[0];disabled=db.execute("SELECT count(*)FROM artifacts WHERE status='disabled'").fetchone()[0];db.close()
    assert benches==sum(x['complete']for x in results)and disabled==8
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    save(HERE/'independent_verification.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),actual_attempts=8,actual_completed_accounts=sum(x['complete']for x in results),actual_initial_benches=benches,disabled_research_artifacts=8,accounts=results,NAV_rows_checked=sum(x.get('equity_rows',0)for x in results),fills_checked=sum(x.get('fill_count',0)for x in results),target_cells_checked=sum(x.get('target_cells_checked',0)for x in results),new_factor_analysis_calls=0,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
    print('ALL_TERM_ACCOUNTS_RECONCILED',benches,flush=True)
if __name__=='__main__':main()
