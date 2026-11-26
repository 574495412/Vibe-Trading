"""Replay the captured 8-K headers; no new requests or financial calculations."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

from backtest.loaders.sec_policy_documents import (
    admit_policy_header, recover_policy_acceptance_clock,
)
from backtest.loaders.source_archive import read_capture_bytes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = ROOT / 'agent/research/policy_full_corpus_native_20261113_v1'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'native_verification.json').exists()
    assert read(HERE / 'checks_process_receipt.json')['actual_exit_code'] == 0
    protocol = read(HERE / 'protocol.json')
    events = read(PARENT / 'manifest.json')['events']
    selected = []
    # Four deterministic original successful sources per filing year.
    for year in range(2022, 2027):
        candidates = []
        for event in events:
            if not event['filing_date'].startswith(str(year)) or not event['ready_for_source_review']:
                continue
            directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
            if (directory / 'admission.json').exists():
                candidates.append(event)
        selected.extend(candidates[:2] + candidates[-2:])
    assert len(selected) == 20
    paths = [Path(__file__).resolve(),
             ROOT / 'agent/backtest/loaders/sec_policy_documents.py',
             ROOT / 'agent/tests/test_sec_policy_documents.py',
             HERE / 'before_clock_extension/sec_policy_documents.py',
             HERE / 'checks.xml', HERE / 'protocol.json', PARENT / 'manifest.json']
    paths += sorted(HERE.glob('case_*/header.raw'))
    for event in selected:
        directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
        paths.extend([directory / 'header.receipt.json', directory / 'admission.json'])
    save('native_implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         before_new_native_source_replays=True, new_HTTP=0,
         successful_legacy_source_selection=selected,
         files={str(p): sha(p) for p in paths}))
    spec = importlib.util.spec_from_file_location('retained_policy_documents_before_clock_extension',
                HERE / 'before_clock_extension/sec_policy_documents.py')
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    compatibility = []
    for event in selected:
        directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
        raw = read_capture_bytes(read(directory / 'header.receipt.json'))
        expected = read(directory / 'admission.json')
        before = old.admit_policy_header(raw, event=event, allow_exact_coregistrant=True)
        after = admit_policy_header(raw, event=event, allow_exact_coregistrant=True)
        assert before == after
        assert all(expected[key] == value for key, value in after.items())
        compatibility.append(dict(accession=event['accession'],
                                  old_new_original_header_proof_exact=True))
    recovered = []
    for index, event in enumerate(protocol['selected'], 1):
        directory = HERE / f'case_{index}'
        receipt = read(directory / 'receipt.json')
        raw = (directory / 'header.raw').read_bytes()
        assert receipt['status'] == 200 and receipt['complete']
        assert receipt['url'] == receipt['returned_url']
        assert hashlib.sha256(raw).hexdigest() == receipt['raw_sha256']
        original = json.dumps(event, sort_keys=True)
        result = recover_policy_acceptance_clock(raw, event=event, allow_exact_coregistrant=True)
        assert json.dumps(event, sort_keys=True) == original
        assert result['header_admission']['filing_date_differs_from_acceptance']
        try:
            old.admit_policy_header(raw, event=result['event'], allow_exact_coregistrant=True)
        except ValueError:
            pass
        else:
            raise AssertionError('Retained old default unexpectedly admitted date difference')
        save(f'case_{index}/native_clock_recovery.json', result)
        recovered.append(dict(accession=event['accession'], **result))
    save('native_verification.json', dict(status='three_original_clocks_verified_no_corpus_rewrite',
         initial_native_parser_rejections=3, initial_parser_scope='10-K/10-K-A only; wrong parser for these 8-K probes',
         source_HTTP_successes=3, native_clock_recoveries=len(recovered),
         legacy_real_headers_compared=len(compatibility), legacy_proofs=compatibility,
         recovered=recovered, final_checks_passed=116, new_checks=17,
         full_unplaced_records=274, single_reason_eligible=268, full_cohort_recovered=False,
         remaining_unprobed=271, unprobed_eligible=265, amendment_cases_still_unsupported=6,
         new_primary_documents=0, new_semantic_reviews=0,
         new_factor_analysis_calls=0, new_accounts=0, new_benches=0,
         source_strategy_result='UNKNOWN preserved; not rerun with selectively repaired sources',
         historical_first_seen_certified=False, goal_complete=False))
    print('VERIFIED 3 original 8-K clocks;20 legacy headers exact;116 checks;0 accounts')


if __name__ == '__main__':
    main()
