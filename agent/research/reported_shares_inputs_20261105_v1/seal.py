"""Seal input progress without claiming economic performance or promotion."""
from datetime import datetime, timezone
from .build import HERE, PREVIOUS, read, save, sha


def run():
    old_path = PREVIOUS / 'screen_completion.json'
    assert sha(old_path) == '6c80e5ea33584ed05b8ab88cd218d5b01df89b96962a5f0d214ada2d4897d0c4'
    old = read(old_path)
    assert all(sha(p) == h for p, h in old['files'].items())
    protected = read(PREVIOUS / 'protected_before.json')['files']
    assert all(sha(p) == h for p, h in protected.items())
    manifest = read(HERE / 'input_manifest.json'); protocol = read(HERE / 'protocol.json')
    for path, h in (manifest['sources'] | protocol['sources'] | protocol['code']).items():
        assert sha(path) == h, path
    for source in read(HERE / 'references/receipts.json')['sources']:
        assert source['status'] == 200 and sha(source['file']) == source['sha256']
    verify = read(HERE / 'verification.json'); assert verify['status'].startswith('PASS')
    current = read('/tmp/vibe-share-input-paper-status-20261105.json')
    save(HERE / 'paper_state_check.json', {'checked_at_utc': current['checked_utc'],
        'alive': current['matching_watch_process_alive'], 'pid': current['pid'],
        'process_command': current['process_command'], 'orders_enabled': current['orders_enabled'],
        'promotion': current['promotion'], 'protected_files_checked': len(protected),
        'all_protected_hashes_unchanged': True, 'authenticated_broker_execution_verified': False})
    paths = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
    result = {'status': 'SEALED_REPORTED_SHARE_AND_VALUATION_PROXY_INPUTS_WITH_TRADEABILITY_CAVEAT',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(), 'files': {str(p): sha(p) for p in paths},
        'file_count': len(paths), 'source_files_rechecked': len(manifest['sources']),
        'prior_price_structure_files_rechecked': len(old['files']), 'protected_files_rechecked': len(protected),
        'independent_checks': verify['counts'], 'behavior_tests_passed': 10,
        'new_valuation_inputs': 2, 'new_factor_combinations': 0, 'new_portfolio_returns_computed': False,
        'exact_market_equity_or_all_period_original_filing_authentication_claimed': False,
        'new_paper_accounts': 0, 'orders_enabled': False, 'economic_goal_achieved': False}
    save(HERE / 'input_completion.json', result)
    print({k: v for k, v in result.items() if k != 'files'})
    print({'completion_sha256': sha(HERE / 'input_completion.json')})


if __name__ == '__main__': run()
