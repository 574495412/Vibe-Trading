"""Read actual native bench rows and reconcile complete price-return accounts."""
from pathlib import Path
import sqlite3
import pandas as pd
import numpy as np
from common import HERE,read,save,sha


def main():
    batch=HERE/'runtime/accounts_price_return_v2'
    accounts=read(batch/'accounts.json');audits=read(batch/'per_account_audits.json')
    assert len(accounts)==len(audits)==8 and all(r['status']=='ok' and r['bench_rows']==1 for r in accounts)
    assert all(r['complete'] for r in audits)
    financial=['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']
    old={r['key']:r for r in read(HERE/'runtime/accounts_price_return_v1/accounts.json') if r['status']=='ok'}
    parity=[];journals=[]
    for row in accounts:
        run=Path(row['run_dir']);receipt=read(run/'backtest_tool_receipt.json')
        assert receipt['status']=='ok' and receipt['bench_record']['status']=='recorded'
        benches=read(run/'bench_readback.json');assert len(benches)==1 and benches[0]['artifact_id']==row['artifact_id']
        data=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True)
        metrics=pd.read_csv(run/'artifacts/metrics.csv').iloc[0]
        initial=10000.;values=data.equity.to_numpy()
        total=float(values[-1]/initial-1)
        drawdown=float((values/np.maximum.accumulate(np.r_[initial,values])[1:]-1).min())
        expected=next(a for a in audits if a['key']==row['key'])
        np.testing.assert_allclose([expected['total_return'],expected['max_drawdown']],[total,drawdown],rtol=0,atol=1e-12)
        events=read(run/'artifacts/corporate_action_journal.json')
        assert not any(e['kind']=='dividend' for e in events)
        if row['policy']=='momentum':assert any(e['symbol']=='NVDA.US' and e['kind']=='split' and e['ratio']==4 and e['held_size']==1 for e in events)
        journals.append(dict(key=row['key'],events=events))
        if row['key'] in old:
            earlier=Path(old[row['key']]['run_dir'])
            for filename in financial:assert sha(run/'artifacts'/filename)==sha(earlier/'artifacts'/filename),(row['key'],filename)
            parity.append(dict(key=row['key'],financial_files_byte_identical=financial))
    assert len(parity)==6
    # Registry stores are isolated. Query actual rows rather than accepting links.
    with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'bench_history' in tables
        bench_count=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert bench_count==8
        artifacts=db.execute('SELECT COUNT(*) FROM artifacts WHERE status != ?',('disabled',)).fetchone()[0]
        assert artifacts==0
    failed=read(HERE/'runtime/accounts_v1/accounts.json')
    intermediate=read(HERE/'runtime/accounts_price_return_v1/accounts.json')
    save(HERE/'account_verification.json',dict(actual_native_completed_accounts=8,actual_initial_bench_rows=8,
        daily_cash_position_NAV_target_audits_passed=8,independent_total_return_and_drawdown_checks=8,
        six_unaffected_accounts_financially_identical=parity,action_journals=journals,
        original_full_cash_attempts=dict(total=len(failed),failed=sum(r['status']!='ok' for r in failed)),
        first_price_return_attempts=dict(total=len(intermediate),failed=sum(r['status']!='ok' for r in intermediate)),
        failed_prefix_returns_not_used=True,metric='Net price-return excluding all cash dividends',
        all_local_artifacts_disabled=True,original_cash_and_failed_action_records_retained=True,
        completed_accounts=audits,production_eligible=False,broader_goal_complete=False))
    print('VERIFIED8 actual native accounts,8 SQLite initial benches,8 full path audits;6 unchanged account paths byte-identical')


if __name__=='__main__':main()
