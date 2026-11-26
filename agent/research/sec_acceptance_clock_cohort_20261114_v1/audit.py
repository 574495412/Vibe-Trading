"""Read original bytes and native proofs; no independent financial engine."""
from pathlib import Path
import hashlib
import importlib.util
import json
import xml.etree.ElementTree as ET

from backtest.loaders.sec_policy_documents import policy_source_acceptance_clock, admit_policy_header
from backtest.loaders.source_archive import read_capture_bytes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PILOT = ROOT / 'agent/research/sec_acceptance_clock_probe_20261114_v1'
PARENT = ROOT / 'agent/research/policy_full_corpus_native_20261113_v1'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def raw_for(directory):
    receipt = read(directory / 'receipt.json')
    assert receipt['status'] == 200 and receipt['complete']
    assert receipt['url'] == receipt['returned_url']
    if (directory / 'header.raw').exists():
        raw = (directory / 'header.raw').read_bytes()
    else:
        ref = receipt['reused']
        raw = (Path(ref['raw_path']).read_bytes() if ref['kind'] == 'pilot_raw'
               else read_capture_bytes(read(ref['receipt_path'])))
    assert hashlib.sha256(raw).hexdigest() == receipt['raw_sha256']
    return raw


def main():
    assert not (HERE / 'verification.json').exists()
    assert read(HERE / 'checks_v2_process_receipt.json')['actual_exit_code'] == 0
    assert read(HERE / 'continuation_1/process_receipt.json')['actual_exit_code'] == 0
    assert read(HERE / 'resolve_interrupted_process_receipt.json')['actual_exit_code'] == 0
    suites = ET.parse(HERE / 'checks_v2.xml').getroot()
    tests = sum(int(s.attrib.get('tests', 0)) for s in suites.iter('testsuite'))
    assert tests == 109
    for s in suites.iter('testsuite'):
        assert int(s.attrib.get('failures', 0)) == int(s.attrib.get('errors', 0)) == 0
    for protocol in [HERE / 'protocol.json', HERE / 'continuation_1/protocol.json',
                     HERE / 'interrupted_request_resolution/protocol.json']:
        for path, digest in read(protocol)['hashes'].items():
            assert sha(path) == digest, path
    events = read(HERE / 'protocol.json')['events']
    overrides = {}
    lineage = []
    for event in events:
        sid = event['cik']+'__'+event['accession']
        candidates = [p for p in [HERE / 'runtime' / sid,
                      HERE / 'continuation_1/runtime' / sid]
                      if (p / 'result.json').exists()]
        if not candidates:
            directory = HERE / 'interrupted_request_resolution'
            stored = read(directory / 'result.json')
            assert stored['source_id'] == sid and stored['status'] == 'new_source_clock_verified'
        else:
            assert len(candidates) == 1
            directory = candidates[0]
            stored = read(directory / 'result.json')
        proof = policy_source_acceptance_clock(raw_for(directory), event=event,
                                                allow_exact_coregistrant=True)
        assert proof == stored['proof']
        assert not proof['primary_document_admitted'] and not proof['semantic_review_available']
        overrides[sid] = dict(published_at=proof['published_at'],
                             available_at=proof['modeled_available_at'],
                             source_header_sha256=proof['header_sha256'],
                             original_reasons=event['reasons'], form=event['form'],
                             source_clock_verified=True, source_semantics_admitted=False)
        lineage.append(dict(source_id=sid, receipt_path=str(directory / 'receipt.json'),
                            receipt_sha256=sha(directory / 'receipt.json'),
                            result_path=str(directory / 'result.json'),
                            result_sha256=sha(directory / 'result.json')))
    assert len(overrides) == 274
    spec = importlib.util.spec_from_file_location('before_source_clock_only',
                          HERE / 'before_clock_only_extension/sec_policy_documents.py')
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    selected = read(PILOT / 'native_implementation_freeze.json')['successful_legacy_source_selection']
    assert len(selected) == 20
    for event in selected:
        directory = PARENT / 'runtime/corpus' / (event['cik']+'__'+event['accession'])
        raw = read_capture_bytes(read(directory / 'header.receipt.json'))
        expected = read(directory / 'admission.json')
        before = old.admit_policy_header(raw, event=event, allow_exact_coregistrant=True)
        after = admit_policy_header(raw, event=event, allow_exact_coregistrant=True)
        assert before == after
        assert all(expected[k] == v for k, v in after.items())
    save('verified_clock_overrides.json', overrides)
    save('clock_lineage.json', lineage)
    save('verification.json', dict(status='all274_original_header_clocks_verified_semantics_unknown',
         verified_clocks=274, unplaced_clocks=0, native_clock_replays=274,
         original_default_proofs_exact=20, final_checks_passed=109, new_checks=20,
         initial_checks='collection failed on test import;zero bodies executed;retained',
         initial_preflight='stopped before HTTP upon finding five existing successful sources;reused instead',
         original_batch='interrupted after45 closed proofs;one request outcome unknown;actual exit unknown',
         continuation='228 previously unattempted records complete;223 new HTTP200 and5 source reuses',
         explicit_recovery='one separately frozen GET returned200;does not rewrite original unknown request outcome',
         new_observed_HTTP200=266, previously_successful_source_reuses=8,
         request_without_observed_response=1, original_source_records_modified=0,
         amendments_clock_only=6, new_primary_documents=0, new_semantic_reviews=0,
         historical_first_seen_certified=False, modeled_delay='acceptance+1h,not measured dissemination',
         new_accounts=0, new_benches=0, new_factor_analysis_calls=0, goal_complete=False))
    print('VERIFIED 274 native clocks;20 default proofs exact;109 checks;0 accounts')


if __name__ == '__main__':
    main()
