"""Seal input-only research; do not claim an economic or execution result."""
from datetime import datetime, timezone
from .readiness_v2 import HERE, PREVIOUS, read, save, sha


def run():
    assert not (HERE / 'input_completion.json').exists()
    prior = PREVIOUS / 'screen_completion.json'
    assert sha(prior) == 'ddf818bd5a471631feed20f1127f1b583508a8b6b7a2c99b290a5bd56b18b182'
    previous = read(prior)
    assert all(sha(path) == digest for path, digest in previous['files'].items())
    protected = read(PREVIOUS / 'protected_before.json')['files']
    assert all(sha(path) == digest for path, digest in protected.items())
    protocol = read(HERE / 'factor_protocol.json')
    assert all(sha(path) == digest for path, digest in (protocol['sources'] | protocol['code']).items())
    sources = read(HERE / 'readiness_summary_v2.json')['sources']
    assert all(sha(path) == digest for path, digest in sources.items())
    audit = read(HERE / 'verification.json')
    assert audit['status'] == 'PASS_INDEPENDENT_RAW_SEC_QUARTER_SELECTION_AND_FACTOR_ARITHMETIC'
    assert sha(HERE / 'features.json') == audit['features_sha256']
    assert sha(HERE / 'verify.py') == audit['verification_code_sha256']
    for source in read(HERE / 'references/receipts.json')['sources']:
        assert sha(source['file']) == source['sha256']
    assert '4 passed' in (HERE / 'tests.log').read_text()
    diagnostics = read(HERE / 'diagnostics.json')
    assert sha(HERE / 'sector_ranks.json') == diagnostics['sector_ranks_sha256']
    assert all(sha(p) == h for p, h in diagnostics['sources'].items())
    files = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
    receipt = {'status': 'SEALED_QUARTERLY_CHANGE_INPUTS_NOT_ACCOUNT_RETURN_EVIDENCE',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(),
        'new_factor_inputs': 2, 'coverage_denominator': 22500, 'EQ_known': 15658, 'SQ_known': 14225,
        'decision_clocks_verified': audit['issuer_decision_clocks_checked'],
        'filings_verified_against_current_API': audit['distinct_selected_filings_checked'],
        'linked_factor_values_or_unknowns_verified': audit['linked_factor_values_or_unknowns_checked'],
        'unlinked_unknowns_verified': audit['unlinked_factor_unknowns_checked'],
        'behavior_tests_passed': 4, 'original_quarterly_html_authentication_claimed': False,
        'prior_cash_yield_files_verified_unchanged': len(previous['files']),
        'protected_files_verified_unchanged': len(protected), 'source_files_verified': len(sources),
        'files': {str(p): sha(p) for p in files}, 'file_count': len(files),
        'new_strategy_combinations': 0, 'new_portfolio_returns_computed': False,
        'new_paper_accounts': 0, 'orders_enabled': False, 'economic_goal_achieved': False}
    save(HERE / 'input_completion.json', receipt)
    print({k: v for k, v in receipt.items() if k != 'files'})
    print({'completion_sha256': sha(HERE / 'input_completion.json')})


if __name__ == '__main__': run()
