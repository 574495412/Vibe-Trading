"""Complete the frozen unknown-clock header cohort using native source owners."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import hashlib
import json
import os
import shutil
import signal
import time

from backtest.loaders.sec_earnings_text import capture_text
from backtest.loaders.sec_filing_headers import filing_header_url
from backtest.loaders.sec_policy_documents import policy_source_acceptance_clock
from backtest.loaders.source_archive import read_capture_bytes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PARENT = ROOT / 'agent/research/policy_full_corpus_native_20261113_v1'
PILOT = ROOT / 'agent/research/sec_acceptance_clock_probe_20261114_v1'
STOP = None


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def stopped(signum, frame):
    global STOP
    STOP = 'requested_signal_' + str(signum)


def main():
    global STOP
    assert not (HERE / 'protocol.json').exists(), 'Do not implicitly restart or retry'
    assert read(HERE.parent / 'checks_v2_process_receipt.json')['actual_exit_code'] == 0
    interrupted = read(HERE.parent / 'interruption_audit.json')
    assert interrupted['status'] == 'interrupted_process_missing'
    manifest = read(PARENT / 'manifest.json')
    events = [e for e in manifest['events'] if e['published_at'] is None]
    assert len(events) == 274
    old_protocol = read(HERE.parent / 'protocol.json')
    assert events == old_protocol['events']
    events = [e for e in events if not (HERE.parent / 'runtime' / (e['cik']+'__'+e['accession'])).exists()]
    assert len(events) == 228
    reuses = {}
    for directory in sorted(PILOT.glob('case_*')):
        receipt = read(directory / 'receipt.json')
        assert receipt['status'] == 200 and receipt['complete']
        assert receipt['url'] == receipt['returned_url']
        assert sha(directory / 'header.raw') == receipt['raw_sha256']
        reuses[receipt['url']] = dict(kind='pilot_raw', receipt_path=str(directory / 'receipt.json'),
                                    raw_path=str(directory / 'header.raw'), sha256=receipt['raw_sha256'])
    assert len(reuses) == 3
    for event in events:
        url = filing_header_url(event['cik'], event['accession'])
        catalog = manifest['sources'].get(url)
        if catalog:
            assert catalog['state'] == 'reuse_successful_source', 'Never retry prior failed source'
            selected = catalog['selected']
            assert selected['kind'] == 'native_capture'
            receipt = read(selected['receipt_path'])
            raw = read_capture_bytes(receipt)
            assert hashlib.sha256(raw).hexdigest() == selected['document_sha256']
            reuses[url] = dict(kind='native_archive', receipt_path=selected['receipt_path'],
                               sha256=selected['document_sha256'])
    reuses = {url: value for url, value in reuses.items()
              if any(filing_header_url(e['cik'], e['accession']) == url for e in events)}
    assert len(reuses) == 5
    for event in events:
        directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
        assert sorted(p.name for p in directory.iterdir()) == ['result.json']
        url = filing_header_url(event['cik'], event['accession'])
        assert url not in manifest['sources'] or url in reuses
    owners = [ROOT / p for p in ['agent/backtest/loaders/sec_policy_documents.py',
              'agent/backtest/loaders/sec_earnings_text.py', 'agent/backtest/loaders/sec_filing_headers.py',
              'agent/backtest/loaders/_http.py', 'agent/backtest/loaders/sec_edgar_client.py',
              'agent/tests/test_sec_policy_source_clock.py']]
    owners += [Path(__file__).resolve(), PARENT / 'manifest.json',
               PILOT / 'evidence_manifest.json', HERE.parent / 'checks_v2.xml',
               HERE.parent / 'interruption_audit.json', HERE.parent / 'protocol.json']
    save(HERE / 'protocol.json', dict(frozen_at=now(), stage='Before new source requests',
         role='Only 228 previously unattempted records of frozen 274-record source-clock cohort',
         interruption='45 closed proofs reused outside this batch;1 unobserved request not retried or called successful',
         events=events, reuses=reuses, new_HTTP_maximum=223, successful_source_reuses=5,
         amendments='Retain six version-link errors; locate update clocks only, never treat as new authorizations.',
         missing='Any incomplete, denied, mismatched, missing or ambiguous header stays unplaced; no date substitution.',
         clock='Original exact header New York acceptance must equal raw submissions UTC instant; legal filing date checked separately; modeled availability remains +1h.',
         minimum_free_bytes=1024**3, maximum_response_bytes=2*1024**2,
         maximum_study_bytes=64*1024**2, stop_globally_on=[403, 429], retries=0,
         hashes={str(p): sha(p) for p in owners}, new_accounts=0, new_benches=0,
         new_factor_analysis_calls=0, original_records_modified=0, goal_complete=False))
    runtime = HERE / 'runtime'
    runtime.mkdir()
    save(runtime / 'process.json', dict(pid=os.getpid(), started_at=now(),
         command='PYTHONPATH=agent .venv/bin/python ' + str(Path(__file__).resolve())))
    for sig in [signal.SIGINT, signal.SIGTERM]:
        signal.signal(sig, stopped)
    counts = Counter()
    http = Counter()
    results = []
    overrides = {}
    start = time.monotonic()
    for event in events:
        if STOP:
            break
        if shutil.disk_usage(HERE).free < 1024**3 + 8*1024**2:
            STOP = 'disk_floor'
            break
        if sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file()) > 58*1024**2:
            STOP = 'study_size_limit'
            break
        sid = event['cik'] + '__' + event['accession']
        directory = runtime / sid
        directory.mkdir()
        url = filing_header_url(event['cik'], event['accession'])
        row = dict(source_id=sid, status='unknown', original_reasons=event['reasons'],
                   form=event['form'], symbols=event['symbols'], started_at=now())
        try:
            if url in reuses:
                reused = reuses[url]
                raw = (Path(reused['raw_path']).read_bytes() if reused['kind'] == 'pilot_raw'
                       else read_capture_bytes(read(reused['receipt_path'])))
                assert hashlib.sha256(raw).hexdigest() == reused['sha256']
                receipt = dict(url=url, returned_url=url, status=200, complete=True,
                               new_HTTP=False, reused=reused, raw_sha256=reused['sha256'])
            else:
                save(directory / 'request.json', dict(url=url, requested_at=now(), maximum_attempts=1))
                response = capture_text(url, maximum_bytes=2*1024**2)
                raw = response.body
                (directory / 'header.raw').write_bytes(raw)
                receipt = dict(url=url, returned_url=response.returned_url, status=response.status_code,
                               complete=response.complete, captured_at=now(), bytes=len(raw),
                               new_HTTP=True, raw_sha256=sha(directory / 'header.raw'))
                http[str(response.status_code)] += 1
            save(directory / 'receipt.json', receipt)
            if receipt['status'] in [403, 429]:
                STOP = 'provider_denied_' + str(receipt['status'])
                raise ValueError(STOP)
            if not (receipt['status'] == 200 and receipt['complete'] and receipt['returned_url'] == url):
                raise ValueError('Unsuccessful, incomplete or redirected source header')
            proof = policy_source_acceptance_clock(raw, event=event, allow_exact_coregistrant=True)
            save(directory / 'clock_proof.json', proof)
            row.update(status='source_clock_verified_semantics_unknown', proof=proof)
            overrides[sid] = dict(published_at=proof['published_at'],
                                 available_at=proof['modeled_available_at'],
                                 original_reasons=event['reasons'], form=event['form'],
                                 source_header_sha256=proof['header_sha256'],
                                 source_clock_verified=True, source_semantics_admitted=False)
        except Exception as error:
            row['reason'] = type(error).__name__ + ': ' + str(error)[:800]
        row['completed_at'] = now()
        save(directory / 'result.json', row)
        results.append(row)
        counts[row['status']] += 1
        progress = dict(pid=os.getpid(), attempted=len(results), total=len(events),
                        counts=dict(counts), new_HTTP_status_counts=dict(http),
                        elapsed_seconds=time.monotonic()-start, updated_at=now())
        save(runtime / 'progress.json', progress)
        if len(results) % 25 == 0:
            print('PROGRESS', len(results), dict(counts), dict(http), flush=True)
    save(HERE / 'clock_overrides.json', overrides)
    save(HERE / 'terminal.json', dict(status='stopped' if STOP else 'complete', stop_reason=STOP,
         attempted=len(results), planned=228, unattempted=228-len(results),
         source_clocks_verified=len(overrides), unplaced_remaining=228-len(overrides),
         counts=dict(counts), new_HTTP_status_counts=dict(http),
         completed_at=now(), elapsed_seconds=time.monotonic()-start,
         new_accounts=0, new_benches=0, new_factor_analysis_calls=0,
         original_source_records_modified=0, historical_first_seen_certified=False, goal_complete=False))
    print('TERMINAL', read(HERE / 'terminal.json'), flush=True)


if __name__ == '__main__':
    main()
