"""Research evidence checks beyond unit tests and native lifecycle success."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    rows = read(HERE / 'results.json')['accounts']; assert len(rows) == 32
    batch = HERE / 'runtime/accounts_v1'
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        assert db.execute('select count(*) from bench_history').fetchone()[0] == 32
        assert db.execute('select count(*) from artifacts').fetchone()[0] == 35
        assert db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0] == 0
    lifecycle = read(batch / 'evaluation_receipts.json')
    assert len(lifecycle['strategies']) == 32 and len(lifecycle['factors']) == 3
    pairs = []
    for market in ['US', 'HK']:
        for policy in ['momentum', 'day2', 'day3', 'benchmark']:
            for cost in ['standard', 'stress']:
                gross, zero = [next(r for r in rows if r['market'] == market and r['policy'] == policy and r['cost'] == cost and r['claim'] == claim) for claim in ['gross', 'zero']]
                files = []
                for name in ['equity.csv', 'positions.csv', 'target_positions.csv', 'fills.jsonl', 'trades.csv', 'cash_account_journal.json']:
                    left, right = [Path(r['run_dir']) / 'artifacts' / name for r in [gross, zero]]
                    files.append({'file': name, 'gross_sha256': sha(left), 'zero_sha256': sha(right), 'equal': sha(left) == sha(right)})
                pairs.append({'market': market, 'policy': policy, 'cost': cost, 'financial_bytes_equal': all(r['equal'] for r in files), 'files': files})
    previous = read(HERE.parent / 'acceleration_filing_revalidation_20261111_v1/results.json')
    controls = []
    for policy in ['momentum', 'benchmark']:
        for cost in ['standard', 'stress']:
            for claim in ['gross', 'zero']:
                new = next(r for r in rows if r['market'] == 'US' and r['policy'] == policy and r['cost'] == cost and r['claim'] == claim)
                old = next(r for r in previous['accounts'] if r['policy'] == policy and r['cost'] == cost and r['claim'] == claim)
                paths = [Path(r['run_dir']) / 'artifacts/equity.csv' for r in [new, old]]
                actual, archived = [pd.read_csv(p, index_col=0, parse_dates=True) for p in paths]
                assert actual.index.equals(archived.index)
                columns = ['ret', 'equity', 'drawdown']
                delta = float(np.abs(actual[columns].to_numpy() - archived[columns].to_numpy()).max())
                controls.append({'policy': policy, 'cost': cost, 'claim': claim, 'nav_max_difference': delta,
                                 'financial_path_equal': delta < 1e-8, 'files': {str(p): sha(p) for p in paths}})
    assert '17 passed' in (HERE / 'tests_final.log').read_text()
    document = read(HERE / 'source_readback.json')
    assert document['native_read_document']['pages_read'] == 19 and not document['full_manuscript_read']
    validation_files = [Path(__file__), HERE / 'tests_final.log', HERE / 'source_readback.json',
        ROOT / 'agent/src/factors/zoo/core/equity_intraday_momentum_252_21.py',
        ROOT / 'agent/tests/factors/test_equity_intraday_momentum.py', ROOT / 'agent/tests/factors/test_core_registry.py',
        batch / 'evaluation_receipts.json']
    save(HERE / 'validation.json', {'tests_passed': 17, 'actual_sqlite_bench': 32, 'registered_artifacts': 35,
        'enabled_artifacts': 0, 'gross_zero_pairs': pairs, 'previous_us_control_paths': controls,
        'native_document_pages_read': 19, 'full_manuscript_read': False, 'video_transcript_read': False,
        'files': {str(p): sha(p) for p in validation_files}})
    print('VALIDATED', len(rows), 'accounts;', sum(r['financial_bytes_equal'] for r in pairs), 'equal claim pairs;', sum(r['financial_path_equal'] for r in controls), 'prior control matches', flush=True)


if __name__ == '__main__':
    main()
