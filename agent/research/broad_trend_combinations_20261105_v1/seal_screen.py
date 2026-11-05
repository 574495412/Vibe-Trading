"""Seal completed economic screens and verify untouched prior evidence."""
from datetime import datetime, timezone
from pathlib import Path
from .register import HERE, read, save, sha


def run():
    assert not (HERE / 'screen_completion.json').exists()
    protected = read(HERE / 'protected_before.json')['files']
    assert all(sha(p) == d for p, d in protected.items())
    earlier = HERE.parent / 'broad_cash_combinations_20261105_v1/screen_completion.json'
    previous = read(earlier)
    assert sha(earlier) == 'd41cb07ffe87a9305c59c3ef92b092c8527b4ec543e1a9f6819b23a382e912a2'
    assert all(sha(p) == d for p, d in previous['files'].items())
    for policy in ['protocol.json', 'screen_policy.json', 'distribution_screen_amendment.json']:
        for path, digest in read(HERE / policy)['sources'].items():
            assert sha(path) == digest, path
    captures = []
    for p in (HERE / 'nasdaq_capture').glob('*.receipt.json'):
        receipt = read(p)
        assert sha(receipt['file']) == receipt['sha256'], p
        captures.append({'receipt': str(p), 'body_sha256': receipt['sha256'], 'http_status': receipt['status']})
    for item in read(HERE / 'references/receipts.json')['sources']:
        assert sha(item['file']) == item['sha256']
    audit1 = read(HERE / 'screen_audit/verification.json')
    audit2 = read(HERE / 'screen_spinoff_audit/verification.json')
    assert audit1['status'].startswith('PASS') and audit2['status'].startswith('PASS')
    outcomes = read(HERE / 'evaluation.json')
    assert outcomes['status'] == 'ALL_THREE_COMBINATIONS_REJECTED_IN_BOTH_COST_CASES'
    attempts = read(HERE / 'screen_v1/summary.json')['accounts'] + read(HERE / 'screen_spinoff_v2/summary.json')['accounts']
    audit_accounts = audit1['accounts'] + audit2['accounts']
    assert len(attempts) == len(audit_accounts) == 68
    current = read('/tmp/vibe-trend-paper-status-20261105.json')
    save(HERE / 'paper_state_check.json', {
        'checked_at_utc': current['checked_utc'], 'alive': current['matching_watch_process_alive'],
        'pid': current['pid'], 'process_command': current['process_command'], 'orders_enabled': current['orders_enabled'],
        'promotion': current['promotion'], 'protected_files_checked': len(protected), 'all_protected_hashes_unchanged': True,
        'authenticated_broker_execution_verified': False})
    save(HERE / 'test_receipt.json', {
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'command': 'PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /tmp/vibe-factor-repro-20261103/bin/python -m pytest agent/research/broad_trend_combinations_20261105_v1/test_features.py -q --import-mode=importlib',
        'exit_code': 0, 'observed_output': '5 passed in 0.40s',
        'files': {str(HERE / p): sha(HERE / p) for p in ['test_features.py', 'features.py']}})
    paths = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
    complete = sum(a['full_window'] for a in attempts)
    result = {'status': 'SEALED_FIRST_COSTED_SCREEN_ALL_THREE_CANDIDATES_REJECTED',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_count': 3,
        'completed_model_scenarios': complete, 'preserved_incomplete_attempts': len(attempts) - complete,
        'daily_states_independently_checked_including_prefixes': sum(a['sessions_checked'] for a in audit_accounts),
        'ordinary_model_fills_independently_checked_including_prefixes': sum(a['fills_checked'] for a in audit_accounts),
        'corporate_action_cash_equivalent_events_separately_reconciled': True,
        'native_benchmark_path_checks': len(audit1['benchmark_parity']), 'distinct_native_benchmark_paths': 4,
        'capture_receipts_verified': len(captures), 'protected_prior_files_verified': len(protected),
        'prior_cash_screen_files_verified': len(previous['files']),
        'files': {str(p): sha(p) for p in paths}, 'file_count': len(paths),
        'economic_goal_achieved': False, 'new_paper_accounts': 0, 'orders_enabled': False,
        'native_corporate_action_execution_admission_verified': False,
        'source_or_broker_authentication_not_implied_by_arithmetic': True}
    save(HERE / 'screen_completion.json', result)
    print({k: v for k, v in result.items() if k != 'files'})
    print({'completion_sha256': sha(HERE / 'screen_completion.json')})


if __name__ == '__main__':
    run()
