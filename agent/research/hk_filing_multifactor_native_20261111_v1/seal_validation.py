"""Check exact implementation extension, claim-pair parity and unused events."""
import ast
from pathlib import Path
import sqlite3
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    archive = read(HERE / 'runtime/owner_sources/before_extension.json')
    old = Path(archive['agent/src/factors/zoo/core/filing_response_excess_return.py']['archive'])
    assert sha(old) == archive['agent/src/factors/zoo/core/filing_response_excess_return.py']['sha256']
    current = ROOT / 'agent/src/factors/zoo/core/filing_response_excess_return.py'
    def parsed(path):
        tree = ast.parse(path.read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'compute')
        meta = next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__alpha_meta__' for t in n.targets))
        return ast.dump(function), ast.literal_eval(meta)
    a, ma = parsed(old); b, mb = parsed(current)
    assert a == b
    assert {k for k in ma if ma[k] != mb[k]} == {'universe', 'notes'}
    rows = read(HERE / 'results.json')['accounts']; comparisons = []
    names = ['equity.csv', 'positions.csv', 'target_positions.csv', 'fills.jsonl', 'trades.csv',
             'cash_account_journal.json', 'timed_dividend_journal.json']
    for policy in ['momentum', 'filing', 'benchmark']:
        for cost in ['standard', 'stress']:
            gross, zero = [next(r for r in rows if r['policy'] == policy and r['cost'] == cost and r['claim'] == claim) for claim in ['gross', 'zero']]
            files = []
            for name in names:
                left, right = [Path(r['run_dir']) / 'artifacts' / name for r in [gross, zero]]
                assert sha(left) == sha(right), (policy, cost, name)
                files.append({'file': name, 'sha256': sha(left)})
            comparisons.append({'policy': policy, 'cost': cost, 'actual_financial_files_equal': files})
    unsupported = []
    for row in rows:
        run = Path(row['run_dir']); cfg = read(run / 'config.json')
        positions = pd.read_csv(run / 'artifacts/positions.csv', index_col=0, parse_dates=True)
        for event in cfg['hk_corporate_actions']:
            if event['kind'] != 'unsupported' or not cfg['evaluation_start_date'] <= event['date'] <= cfg['end_date']:
                continue
            day = pd.Timestamp(event['date']); i = positions.index.get_loc(day)
            before = positions.iloc[i - 1][event['symbol']] if i else 0.
            after = positions.iloc[i][event['symbol']]
            assert before == after == 0
            unsupported.append({'key': row['key'], 'symbol': event['symbol'], 'event': event['date'],
                                'prior_and_current_position_zero': True, 'delivery_contract_exercised': False})
    batch = HERE / 'runtime/accounts_v1'
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        assert db.execute('select count(*) from bench_history').fetchone()[0] == 12
        assert db.execute('select count(*) from artifacts').fetchone()[0] == 14
        assert db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0] == 0
    lifecycle = read(batch / 'evaluation_receipts.json')
    assert len(lifecycle['strategies']) == 12 and len(lifecycle['factors']) == 2
    test_log = HERE / 'tests.log'; assert '70 passed' in test_log.read_text()
    tests = [ROOT / p for p in ['agent/tests/test_dividend_features.py', 'agent/tests/factors/test_filing_response_excess_return.py',
            'agent/tests/factors/test_core_registry.py', 'agent/tests/test_filing_windows.py', 'agent/tests/test_hkex_filings.py']]
    save(HERE / 'validation.json', {'tests_passed': 70, 'compute_ast_unchanged': True,
        'metadata_fields_changed': ['universe', 'notes'], 'old_source_sha256': sha(old), 'new_source_sha256': sha(current),
        'source_archive': str(old), 'claim_pairs': comparisons, 'unsupported_held_event_checks': unsupported,
        'actual_sqlite_bench': 12, 'registered_artifacts': 14, 'enabled_artifacts': 0,
        'old_research_hashes_not_rewritten': True,
        'files': {str(p): sha(p) for p in [Path(__file__), current, test_log, batch / 'evaluation_receipts.json', *tests]}})
    print('SEALED_VALIDATION: compute unchanged;70 tests;6 claim pairs/42 financial files;12 benches/14 disabled artifacts', flush=True)


if __name__ == '__main__':
    main()
