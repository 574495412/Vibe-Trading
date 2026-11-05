"""Bind a header-only data repair to the original immutable paper policies."""
from .forward_sources import read, sha, now
from .forward import HERE, RUNTIME
from ..cross_market_promotion_20261104.paper_store import Store, immutable_json


def main():
    plan = read(HERE / 'paper_protocol.json')
    archive = HERE / 'before_transport_fix_v2'
    receipt = read(archive / 'receipt.json')
    assert all(sha(archive / p) == h for p, h in receipt['files'].items())
    assert read(HERE / 'source_transport_probe_v2/summary.json')['transport_and_parser_status'] == 'PASS_8_CURRENT_SOURCES'
    assert '8 passed' in (HERE / 'forward_tests_final.log').read_text()
    for name in plan['accounts']:
        with Store(RUNTIME / 'accounts' / name) as store:
            assert store.ledger.policy['paper_protocol_sha256'] == sha(HERE / 'paper_protocol.json')
            assert not store.ledger.events and not store.ledger.fills and store.ledger.cash == 100000
    changed = ['forward.py', 'forward_sources.py']
    for name in changed:
        assert sha(archive / name) == plan['source_hashes'][str(HERE / name)]
    release = {
        'released_at_utc': now(), 'reason': 'QQQ official distribution API rejects browser User-Agent with406 but accepts normal Requests client header. Same URL/CUSIP/data semantics; captured response equals earlier pinned issuer payload.',
        'paper_protocol_sha256': sha(HERE / 'paper_protocol.json'),
        'prior_source_hashes': plan['source_hashes'],
        'replacement_hashes': {str(HERE / n): sha(HERE / n) for n in changed},
        'archived_previous_sources': {str(archive / n): sha(archive / n) for n in changed},
        'economic_or_account_policy_changed': False, 'accounts_reset': False,
        'native_engine_changed': False, 'source_units_or_dividend_values_changed': False,
        'forward_account_events_before_release': 0,
        'failed_request_receipts_retained': str(HERE / 'source_transport_probe/receipts.json'),
        'successful_transport_receipts_sha256': sha(HERE / 'source_transport_probe_v2/receipts.json'),
        'tests_sha256': sha(HERE / 'forward_tests_final.log'), 'release_code_sha256': sha(__file__),
        'orders_enabled': False,
    }
    immutable_json(HERE / 'paper_transport_release_v2.json', release)
    print({'release_sha256': sha(HERE / 'paper_transport_release_v2.json'), 'accounts_reset': False})


if __name__ == '__main__':
    main()
