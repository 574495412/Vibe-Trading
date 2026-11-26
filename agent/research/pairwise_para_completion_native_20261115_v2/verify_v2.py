"""Reconcile real funded outputs and SQLite benches, not a return simulator."""
from pathlib import Path
from datetime import datetime,timezone
import sqlite3
from common import HERE,read,save,sha
from audit_cash import audit_account
def main():
    p=read(HERE/'protocol.json');r=read(HERE/'native_results.json');frozen=read(HERE/'implementation_freeze.json')
    prepared=dict(score_policy='baseline',calendars=dict(monthly=dict(decisions=[v[0]for v in p['monthly'].values()],executions=list(p['monthly']))))
    protocol=dict(markets=dict(US=dict(start='2023-04-03',end='2026-09-30',top_k=10,budget=1.,replay_split='2025-01-01')),replacement_limit=1)
    db=sqlite3.connect((HERE/'runtime/accounts/strategy_store.db').as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row;checked=[]
    for account in r['accounts']:
        run=Path(account['run_dir']);receipt=read(run/'backtest_tool_receipt.json');row=dict(account,market='US',horizon='monthly',status=account.get('native_status'),bench=receipt.get('bench_record'))
        save(run/'research_provenance.json',dict(config_sha256=sha(run/'config.json'),signal_sha256=sha(run/'code/signal_engine.py'),bridge_sha256=sha(run/'data_bridge.yaml'),source='Actual native frozen pairwise strategy and source availability controls'))
        audit=audit_account(row,prepared,protocol,db)
        if audit['complete']:
            assert abs(audit['calendar_cagr']-account['calendar_cagr'])<1e-12
            if account['policy']=='control':
                for name,h in p['original_financial_hashes'][account['cost']].items():assert sha(run/name)==h
                audit['original7financial_files_exact']=True
        if account['policy']=='expanded_control' and audit['complete']:
            import pandas as pd
            original=Path(p['baseline_runs'][account['cost']])
            for name,h in p['original_financial_hashes'][account['cost']].items():
                if name.endswith('equity.csv'):
                    x=pd.read_csv(original/name,index_col=0); y=pd.read_csv(run/name,index_col=0)
                    pd.testing.assert_frame_equal(x[['ret','equity','drawdown']],y[['ret','equity','drawdown']],check_exact=True)
                    audit['automatic_universe_benchmark_differs_due_to_execution_code']=True
                    audit['max_automatic_benchmark_equity_difference']=float((x.benchmark_equity-y.benchmark_equity).abs().max())
                    audit['automatic_benchmark_relative_metrics_comparable']=False
                elif name.endswith(('positions.csv','target_positions.csv')):
                    x=pd.read_csv(original/name,index_col=0); y=pd.read_csv(run/name,index_col=0)
                    pd.testing.assert_frame_equal(x,y[x.columns],check_exact=True)
                    assert (y['PSKY.US']==0).all()
                else: assert sha(run/name)==h,(account['key'],name)
            audit['original503_account_NAV_fills_cash_positions_exact_extra_zero_child_automatic_benchmark_excluded']=True
        assert db.execute('select status from artifacts where id=?',(account['artifact_id'],)).fetchone()[0]=='disabled'
        checked.append(audit);print('PAIRWISE_CASH_AUDITED',account['key'],audit['complete'],flush=True)
    n=db.execute('select count(*)from bench_history').fetchone()[0];db.close();assert n==sum(a['complete']for a in checked)
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    save(HERE/'independent_account_verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),actual_attempts=6,complete_accounts=sum(a['complete']for a in checked),actual_initial_benches=n,accounts=checked,NAV_rows_checked=sum(a.get('equity_rows',0)for a in checked),fills_checked=sum(a.get('fill_count',0)for a in checked),target_cells_checked=sum(a.get('target_cells_checked',0)for a in checked),goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
if __name__=='__main__':main()
