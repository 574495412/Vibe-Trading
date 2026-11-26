"""Reconcile actual native lifecycles, targets, fills, cash and full NAV."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,sqlite3
import exchange_calendars as xcals
import pandas as pd
from audit_cash import audit_account

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'independent_verification.json').exists()
    original=read(HERE/'native_results.json');protocol=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');assert original['attempts']==10
    frozen=read(HERE/'implementation_freeze.json');correction=read(HERE/'implementation_correction_v2.json')
    for p,h in correction['corrected_owner_hashes'].items():
        assert frozen['owner_hashes'][p]==correction['previous_owner_hashes'][p];frozen['owner_hashes'][p]=h
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    source=read(HERE/'audit_cash_source.json');assert sha(source['source'])==source['sha256']==sha(HERE/'audit_cash.py')
    out=HERE/'runtime';con=sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
    cal=xcals.get_calendar('XNYS');results=[]
    for account in original['accounts']:
        row=dict(account,market='US',horizon='monthly',status=account['native_status'])
        run=Path(row['run_dir']);receipt=read(run/'backtest_tool_receipt.json');row['bench']=receipt['bench_record']
        save(run/'research_provenance.json',dict(config_sha256=sha(run/'config.json'),signal_sha256=sha(run/'code/signal_engine.py'),bridge_sha256=sha(run/'data_bridge.yaml'),
             diagnostic_hash_receipt_created_after_native_completion=True,not_historical_first_seen_certification=True))
        executions=sorted(protocol['monthly'])if row['policy']=='baseline'else prep['expanded_executions']
        decisions=[str(cal.previous_session(pd.Timestamp(d)).date())for d in executions]
        prepared=dict(score_policy='baseline',calendars=dict(monthly=dict(decisions=decisions,executions=executions)))
        audit_protocol=dict(markets=dict(US=dict(start='2023-04-03',end='2026-09-30',top_k=10,budget=1.,replay_split='2025-01-01')),replacement_limit=1)
        result=audit_account(row,prepared,audit_protocol,con);results.append(result)
        assert con.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
        print('INDEPENDENT_ACTUAL',row['key'],result.get('complete'),result.get('calendar_cagr'),result.get('max_nav_error'),flush=True)
    benches=con.execute('SELECT count(*) FROM bench_history').fetchone()[0];artifacts=con.execute('SELECT count(*) FROM artifacts').fetchone()[0];con.close()
    assert artifacts==10 and benches==sum(r['complete']for r in results)
    for r in results:
        if r['complete']:
            assert abs(r['calendar_cagr']-next(x['calendar_cagr']for x in original['accounts']if x['key']==r['key']))<1e-12
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    save(HERE/'independent_verification.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),actual_attempts=10,actual_completed_accounts=sum(r['complete']for r in results),actual_initial_benches=benches,isolated_disabled_artifacts=10,
        accounts=results,actual_NAV_rows_checked=sum(r.get('equity_rows',0)for r in results),actual_fills_checked=sum(r.get('fill_count',0)for r in results),actual_target_cells_checked=sum(r.get('target_cells_checked',0)for r in results),
        complete_source_strategy_B_ETF_replication=False,independent_OOS=False,new_factor_analysis_calls=0,goal_complete=False,orders=0,services_changed=False))
    print('INDEPENDENT_NATIVE_ACCOUNTS_VERIFIED',len(results),benches,flush=True)

if __name__=='__main__':main()
