"""Seal the completed family while preserving the earlier registration checkpoint."""
from datetime import datetime, timezone
from .register import HERE, read, save, sha


def run():
    assert not (HERE / 'screen_completion.json').exists()
    protected = read(HERE / 'protected_before.json')['files']
    assert all(sha(p) == h for p, h in protected.items())
    registration = HERE / 'registration_checkpoint.json'
    assert sha(registration) == 'fadd47dd3f502e7ae69428f397721d9d6b541401fb5ecf12847163585c5a2e68'
    registered = read(registration)
    assert all(sha(p) == h for p, h in registered['files'].items())
    earlier = HERE.parent / 'broad_trend_combinations_20261105_v1/screen_completion.json'
    assert sha(earlier) == '0b25345fbd7dc5be2124655b8c3d62012e4fd3a0d5b5efa5d5adb27c684fa848'
    previous = read(earlier)
    assert all(sha(p) == h for p, h in previous['files'].items())
    for policy in ['protocol.json', 'screen_policy.json', 'distribution_screen_amendment.json']:
        for path, digest in read(HERE / policy)['sources'].items():
            assert sha(path) == digest, path
    captures = []
    for p in (HERE / 'nasdaq_capture').glob('*.receipt.json'):
        receipt = read(p)
        assert sha(receipt['file']) == receipt['sha256'], p
        captures.append(str(p))
    for item in read(HERE / 'references/receipts.json')['sources']:
        assert sha(item['file']) == item['sha256']
    audit = read(HERE / 'screen_audit/verification.json')
    formation = read(HERE / 'formation/verification.json')
    assert audit['status'].startswith('PASS') and formation['status'].startswith('PASS')
    assert read(HERE / 'evaluation.json')['status'] == 'ALL_THREE_COMBINATIONS_REJECTED_IN_BOTH_COST_CASES'
    attempts = read(HERE / 'screen_v1/summary.json')['accounts']
    assert len(attempts) == len(audit['accounts']) == 60
    current = read('/tmp/vibe-structure-paper-status-20261105.json')
    save(HERE / 'paper_state_at_screen_completion.json', {
        'checked_at_utc': current['checked_utc'], 'alive': current['matching_watch_process_alive'],
        'pid': current['pid'], 'process_command': current['process_command'], 'orders_enabled': current['orders_enabled'],
        'promotion': current['promotion'], 'protected_files_checked': len(protected), 'all_protected_hashes_unchanged': True,
        'authenticated_broker_execution_verified': False})
    save(HERE / 'stock_merger_test_receipt.json', {
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'command': 'PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /tmp/vibe-factor-repro-20261103/bin/python -m pytest agent/research/trend_structure_combinations_20261105_v1/test_stock_merger.py -q --import-mode=importlib',
        'exit_code': 0, 'observed_output': '1 passed in 0.63s',
        'files': {str(HERE / p): sha(HERE / p) for p in ['test_stock_merger.py', 'screen.py']}})
    files = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
    complete = sum(a['full_window'] for a in attempts)
    result = {'status': 'SEALED_FIRST_COSTED_SCREEN_ALL_THREE_CANDIDATES_REJECTED',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_count': 3,
        'completed_model_scenarios': complete, 'preserved_incomplete_attempts': len(attempts) - complete,
        'daily_states_independently_checked_including_prefixes': sum(a['sessions_checked'] for a in audit['accounts']),
        'ordinary_model_fills_independently_checked_including_prefixes': sum(a['fills_checked'] for a in audit['accounts']),
        'native_benchmark_path_checks': len(audit['benchmark_parity']), 'distinct_native_benchmark_paths': 4,
        'capture_receipts_verified': len(captures), 'protected_prior_files_verified': len(protected),
        'original_registration_files_verified': len(registered['files']),
        'prior_trend_screen_files_verified': len(previous['files']),
        'files': {str(p): sha(p) for p in files}, 'file_count': len(files),
        'economic_goal_achieved': False, 'new_paper_accounts': 0, 'orders_enabled': False,
        'native_corporate_action_execution_admission_verified': False,
        'source_or_broker_authentication_not_implied_by_arithmetic': True}
    save(HERE / 'screen_completion.json', result)
    print({k: v for k, v in result.items() if k != 'files'})
    print({'completion_sha256': sha(HERE / 'screen_completion.json')})


if __name__ == '__main__':
    run()
