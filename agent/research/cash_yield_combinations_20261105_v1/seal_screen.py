"""Seal all source-completion attempts and the unchanged registered hypotheses."""
from datetime import datetime, timezone
from .register import HERE, read, save, sha


def run():
    assert not (HERE / 'screen_completion.json').exists()
    protected = read(HERE / 'protected_before.json')['files']
    assert all(sha(path) == digest for path, digest in protected.items())
    parents = {
        'reported_shares_inputs_20261105_v1/input_completion.json': 'c11480081dad16abbe4bfeb93a19f4f3354618e9c43dd85636c61eb812604a0d',
        'trend_structure_combinations_20261105_v1/screen_completion.json': '6c80e5ea33584ed05b8ab88cd218d5b01df89b96962a5f0d214ada2d4897d0c4'}
    previous_counts = {}
    for relative, digest in parents.items():
        path = HERE.parent / relative
        assert sha(path) == digest
        data = read(path)
        assert all(sha(p) == h for p, h in data['files'].items())
        previous_counts[relative] = len(data['files'])
    assert sha(HERE / 'protocol.json') == 'bbbacbc779383bdf9ba0d49f09f19f6b306f1c7d588fcbb0989005c80574f9fb'
    formation = read(HERE / 'formation/seal.json')
    assert sha(HERE / 'formation/decisions.json') == formation['decisions_sha256']
    assert sha(HERE / 'formation/implementation_seal.json') == formation['implementation_seal_sha256']
    implementation = read(HERE / 'formation/implementation_seal.json')
    assert sha(HERE / 'formation.py') == implementation['code_sha256']
    assert sha(HERE / 'test_formation.py') == implementation['test_sha256']
    assert read(HERE / 'formation/verification.json')['status'].startswith('PASS')
    for name in ['protocol.json', 'screen_policy.json', 'screen_policy_v2.json', 'screen_policy_v3.json',
                 'distribution_screen_amendment.json', 'distribution_screen_amendment_v2.json',
                 'distribution_screen_amendment_v3.json']:
        assert all(sha(p) == h for p, h in read(HERE / name)['sources'].items()), name
    captures = []
    for folder in ['phin_capture', 'remaining_distribution_capture']:
        for path in (HERE / folder).glob('*.receipt.json'):
            receipt = read(path)
            assert sha(receipt['file']) == receipt['sha256']
            captures.append(str(path))
    attempts, audits = [], []
    for folder, code, suffix, audit_dir in [
            ('screen_v1', 'screen.py', '', 'screen_audit'),
            ('screen_phin_v2', 'screen_phin_v2.py', '_v2', 'screen_phin_audit'),
            ('screen_distributions_v3', 'screen_distributions_v3.py', '_v3', 'screen_distributions_audit')]:
        seal = read(HERE / folder / 'implementation_seal.json')
        assert sha(HERE / code) == seal['code_sha256']
        assert sha(HERE / ('screen_policy' + suffix + '.json')) == seal['screen_policy_sha256']
        assert sha(HERE / ('distribution_screen_amendment' + suffix + '.json')) == seal['distribution_amendment_sha256']
        summary = read(HERE / folder / 'summary.json')['accounts']
        audit = read(HERE / audit_dir / 'verification.json')
        assert audit['status'].startswith('PASS') and len(audit['accounts']) == len(summary)
        for account in audit['accounts']:
            assert sha(HERE / folder / (account['account'] + '.json')) == account['source_sha256']
        attempts += summary
        audits.append(audit)
    result = read(HERE / 'evaluation.json')
    assert set(result['candidate_status'].values()) == {'REJECTED'}
    assert len(result['outcomes']) == 4 and all(r['gates']['all_required_controls_complete'] for r in result['outcomes'])
    tests = (HERE / 'behavior_tests.log').read_text()
    assert '7 passed' in tests and 'failed' not in tests
    current = read('/tmp/vibe-cash-yield-paper-status-20261105.json')
    assert current['orders_enabled'] is False
    save(HERE / 'paper_state_at_screen_completion.json', {
        'checked_at_utc': current['checked_utc'], 'alive': current['matching_watch_process_alive'],
        'pid': current['pid'], 'process_command': current['process_command'],
        'orders_enabled': current['orders_enabled'], 'promotion': current['promotion'],
        'protected_files_checked': len(protected), 'all_protected_hashes_unchanged': True,
        'authenticated_broker_execution_verified': False})
    complete = sum(a['full_window'] for a in attempts)
    files = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
    receipt = {'status': 'SEALED_CASH_YIELD_FAMILY_BOTH_CANDIDATES_REJECTED',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_count': 2,
        'prospective_return_first_max_drawdown': .35, 'older_failure_contracts_rewritten': False,
        'completed_model_scenarios': complete, 'preserved_incomplete_attempts': len(attempts) - complete,
        'distinct_latest_configurations': 64, 'latest_incomplete_optional_control_scenarios': 8,
        'daily_states_independently_checked_including_prefixes': sum(a['sessions_checked'] for audit in audits for a in audit['accounts']),
        'ordinary_model_fills_independently_checked_including_prefixes': sum(a['fills_checked'] for audit in audits for a in audit['accounts']),
        'native_benchmark_path_checks': sum(len(audit['benchmark_parity']) for audit in audits),
        'behavior_tests_passed': 7, 'input_study_tests_separately_passed': 10,
        'capture_receipts_verified': len(captures), 'protected_prior_files_verified': len(protected),
        'previous_completion_files_verified': previous_counts,
        'files': {str(p): sha(p) for p in files}, 'file_count': len(files),
        'economic_goal_achieved': False, 'new_paper_accounts': 0, 'orders_enabled': False,
        'native_corporate_action_execution_admission_verified': False,
        'source_or_broker_authentication_not_implied_by_arithmetic': True}
    save(HERE / 'screen_completion.json', receipt)
    print({k: v for k, v in receipt.items() if k != 'files'})
    print({'completion_sha256': sha(HERE / 'screen_completion.json')})


if __name__ == '__main__':
    run()
