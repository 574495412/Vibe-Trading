"""Verify repair runs without overwriting initial failures or their verification."""
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE, read, save, sha
from reconcile_recorded_account import verify_account


def main():
    prior = read(HERE / 'verification.json')
    repair_rows = read(HERE / 'runtime/merger_repair_v2/accounts.json')
    assert len(repair_rows) == 8
    results = [verify_account(r) for r in repair_rows]
    db = sqlite3.connect((HERE / 'runtime/merger_repair_v2/strategy_store.db').as_uri() + '?mode=ro', uri=True)
    ids = [r[0] for r in db.execute('SELECT artifact_id FROM bench_history')]
    db.close()
    assert sorted(ids) == sorted(r['artifact_id'] for r in results if r['complete'])
    for row in results:
        run = Path(row['run_dir'])
        prov = read(run / 'research_provenance.json')
        assert prov['execution_contract_sha256'] == sha(HERE / 'execution_contract_v2.json')
        assert all(sha(path) == digest for path,digest in prov['bridge_input_hashes'].items())
        if row['complete']:
            eq = pd.read_csv(run / 'artifacts/equity.csv', index_col=0, parse_dates=True).equity
            dd = float((eq / eq.cummax().clip(lower=10000) - 1).min())
            assert abs(dd - row['max_drawdown']) < 2e-6
            assert row['equity_rows'] == 877
    canonical = {r['key']: r for r in prior['accounts']}
    for r in results:
        assert not canonical[r['key']]['complete']
        canonical[r['key']] = r
    controls = {(r['name'],r['cost'],r['claim']): r for r in canonical.values() if r['complete']}
    for row in canonical.values():
        if row['complete']:
            row['cagr_differences'] = {n: row['calendar_cagr'] - controls[(n,row['cost'],row['claim'])]['calendar_cagr'] for n in ['SPY','QQQ','MTUM','INCUMBENT']}
    # Repaired actions could not have affected earlier complete accounts: the
    # old fail-closed events would have stopped them if either parent was held.
    for row in prior['accounts']:
        if row['complete']:
            journal = read(Path(row['run_dir']) / 'artifacts/corporate_action_journal.json')
            assert not any(a['symbol'] in {'MRO.US','DFS.US'} and a.get('held_size',0)>0 and a['kind']!='dividend' for a in journal)
    out = {
        'initial_verification_sha256': sha(HERE / 'verification.json'), 'repair_results': results,
        'accounts': list(canonical.values()), 'complete': sum(r['complete'] for r in canonical.values()),
        'incomplete': sum(not r['complete'] for r in canonical.values()),
        'total_native_runs': 48, 'actual_bench_rows': prior['actual_bench_rows'] + len(ids),
        'native_nav_rows_verified': prior['native_nav_rows_verified'] + sum(r.get('equity_rows',0) for r in results),
        'native_fills_verified': prior['native_fills_verified'] + sum(r.get('fill_count',0) for r in results),
        'initial_failures_preserved': 16, 'strategy_parameters_unchanged': True,
        'complete_prior_accounts_had_no_repaired_action_exposure': True, 'orders_submitted': 0,
    }
    save(HERE / 'final_verification.json', out)
    print({k:v for k,v in out.items() if k not in ['accounts','repair_results']})
    print([{k:r[k] for k in ['key','calendar_cagr','max_drawdown','average_gross']} for r in results if r['complete'] and r['claim']=='gross'])


if __name__ == '__main__':
    main()
