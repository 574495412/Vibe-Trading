"""Verify recorded native accounts, clocks, benchmarks and independent targets."""
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sqlite3

import exchange_calendars as xcals
import pandas as pd

from common import HERE, ROOT, read, save, sha
from reconcile_recorded_account import verify_account


def main():
    p = read(HERE / 'protocol.json')
    prep = read(HERE / 'prepared.json')
    receipt = read(HERE / 'input_receipt.json')
    for path, digest in receipt['sources'].items():
        assert sha(path) == digest
    for path, digest in (prep['factor_hashes'] | p['factor_code_sha256']).items():
        assert sha(path) == digest
    rows = read(HERE / 'runtime/main_v1/accounts.json')
    assert len(rows) == len(p['names']) * len(p['costs']) * len(p['claim_cases'])
    results = [verify_account(row) for row in rows]
    db = sqlite3.connect((HERE / 'runtime/main_v1/strategy_store.db').as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    benches = [dict(row) for row in db.execute('SELECT * FROM bench_history')]
    db.close()
    assert {b['artifact_id'] for b in benches} == {r['artifact_id'] for r in results if r['complete']}
    assert len(benches) == sum(r['complete'] for r in results)
    schedule = xcals.get_calendar('XNYS', start='2020-01-01', end='2027-01-01').schedule
    expected_dates = schedule.loc[p['start']:p['end']].index
    for row in results:
        if not row['complete']:
            continue
        run = Path(row['run_dir'])
        equity = pd.read_csv(run / 'artifacts/equity.csv', index_col=0, parse_dates=True).equity
        assert equity.index.equals(expected_dates)
        dd = float((equity / equity.cummax().clip(lower=p['initial_cash']) - 1).min())
        assert abs(dd - row['max_drawdown']) < 2e-6
        row['max_drawdown_recomputed'] = dd
        prov = read(run / 'research_provenance.json')
        assert prov['execution_contract_sha256'] == sha(HERE / 'execution_contract.json')
        for path, digest in prov['bridge_input_hashes'].items():
            assert sha(path) == digest
    controls = {(r['name'],r['cost'],r['claim']): r for r in results if r['complete']}
    for row in results:
        if row['complete']:
            row['cagr_differences'] = {n: row['calendar_cagr'] - controls[(n,row['cost'],row['claim'])]['calendar_cagr'] for n in ['SPY','QQQ','MTUM','INCUMBENT']}
    spec = importlib.util.spec_from_file_location('cf_verify_signal', HERE / 'signal_template.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = {m['symbol']: pd.read_csv(m['path'], index_col=0, parse_dates=True) for m in prep['price_manifest'] if m['symbol'][:-3] not in {'QUAL','QQQ','MTUM'}}
    decisions = read(HERE / 'inputs/quarter_decisions.json')
    target_cells = 0
    for name in ['CF100','CF10P','LOWVOL10P','MOM10P','NPY10P','COMMON_EQ']:
        module.MODE = name
        target = module.SignalEngine().generate(data)
        for day, d in decisions.items():
            for s, series in target.items():
                expected = d['allocations'][name]['weights'].get(s[:-3], 0)
                assert abs(float(series.get(pd.Timestamp(day),0)) - expected) < 1e-10, (name,day,s)
                target_cells += 1
    clocks = 0
    for path, digest in receipt['issuer_file_hashes'].items():
        assert sha(path) == digest
        for day, snap in read(path)['snapshots'].items():
            if snap['status'] != 'AVAILABLE_REPORTED_SHARES':
                continue
            asof = pd.Timestamp(schedule.loc[day, 'close']) + pd.Timedelta(minutes=5)
            assert pd.Timestamp(snap['available_at']) <= asof
            assert 0 <= (asof.date() - pd.Timestamp(snap['observation_date']).date()).days <= 183
            assert snap['report_date'] <= snap['observation_date'] <= snap['filed_date']
            assert all(r['accn'] == snap['accession'] and str(r['val']) == snap['value'] for r in snap['source_rows'])
            clocks += 1
    report = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'accounts': results,
        'complete': sum(r['complete'] for r in results), 'incomplete': sum(not r['complete'] for r in results),
        'actual_bench_rows': len(benches), 'native_nav_rows_verified': sum(r.get('equity_rows',0) for r in results),
        'native_fills_verified': sum(r.get('fill_count',0) for r in results),
        'native_shifted_target_cells_verified': sum(r.get('target_cells_checked',0) for r in results),
        'independent_unshifted_target_cells': target_cells, 'share_snapshot_clock_checks': clocks,
        'raw_source_hash_checks': len(receipt['sources']),
        'account_reconciler': {'path': str(HERE / 'reconcile_recorded_account.py'), 'sha256': sha(HERE / 'reconcile_recorded_account.py'),
                               'origin': 'paper_factor_rd_20261106_v1/verify_native.py, dates/capital/targetcheck schedule generalized; recorded actions only'},
        'native_action_resolver_sha256': sha(ROOT / 'agent/backtest/engines/corporate_action_inputs.py'),
        'all_complete_nav_and_cash_reconciled': True, 'orders_submitted': 0,
    }
    save(HERE / 'verification.json', report)
    print({k:v for k,v in report.items() if k not in ['accounts','account_reconciler']})
    print([{k:r[k] for k in ['key','calendar_cagr','max_drawdown','average_gross']} for r in results if r['complete'] and r['claim']=='gross'])


if __name__ == '__main__':
    main()
