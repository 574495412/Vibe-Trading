"""Bounded, sequential source preparation through the native SEC input owner.

No sentiment, factor selection, portfolio simulation or return calculations.
All existing event cells are deduplicated before public source acquisition.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

from backtest.loaders.sec_earnings_text import capture_text, discover_exhibit, extract_narrative
from backtest.loaders.sec_filing_headers import filing_header_url
from backtest.loaders.source_archive import archive_new_capture

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / 'runtime'
CORPUS = RUNTIME / 'corpus'
REFERENCE = ROOT.parent / 'us_earnings_8k_native_20261112_v1/runtime/reference'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value):
    partial = path.with_name(path.name + '.tmp')
    partial.write_text(json.dumps(value, indent=2) + '\n')
    partial.replace(path)


class CaptureStop(RuntimeError):
    pass


def fetch_stage(directory, name, url, limit, floor, *, reuse=None):
    if shutil.disk_usage(directory).free < floor + limit:
        raise CaptureStop('disk_floor')
    body_path = directory / (name + '.raw')
    receipt_path = directory / (name + '.receipt.json')
    if body_path.exists() or receipt_path.exists():
        raise RuntimeError('Partial event files require explicit audit; no implicit overwrite')
    if reuse:
        raw_path, old_receipt_path = reuse
        old = json.loads(old_receipt_path.read_text())
        body = raw_path.read_bytes()
        if old['url'] != url or old['sha256'] != hashlib.sha256(body).hexdigest():
            raise RuntimeError('Pinned source probe identity mismatch')
        receipt = dict(url=url, returned_url=url, status_code=200,
                       content_type='text/html', complete=True,
                       reused_probe=str(old_receipt_path), captured_at=None,
                       reuse_at=now())
    else:
        response = capture_text(url, maximum_bytes=limit)
        body = response.body
        receipt = dict(url=url, returned_url=response.returned_url,
                       status_code=response.status_code, content_type=response.content_type,
                       complete=response.complete, captured_at=now())
    body_path.write_bytes(body)
    receipt.update(path=str(body_path), bytes=len(body), captured_bytes_sha256=sha(body_path))
    # Only a complete successful response has a complete document hash.
    if receipt['complete'] and receipt['status_code'] == 200:
        receipt['document_sha256'] = receipt['captured_bytes_sha256']
    atomic_json(receipt_path, receipt)
    if receipt['status_code'] in (403, 429):
        raise CaptureStop('provider_denied_' + str(receipt['status_code']))
    if receipt['status_code'] != 200 or not receipt['complete'] or receipt['returned_url'] != url:
        raise ValueError('source_status_size_or_redirect_unknown')
    return body


def process_event(event, capture):
    directory = CORPUS / event['key']
    if directory.exists():
        # Explicit resource-stop resumption only. No prior network/source
        # failure is retried, and no source bytes or receipts may be present.
        previous = directory / 'result.json'
        old = json.loads(previous.read_text())
        if old.get('reason') != 'disk_floor' or old['event'] != event or list(directory.iterdir()) != [previous]:
            raise RuntimeError('Existing source attempt is not an empty resource stop')
        previous.rename(directory / 'result.disk_floor_attempt1.json')
    else:
        directory.mkdir(parents=True, exist_ok=False)
    result = dict(event=event, status='unknown', started_at=now())
    apple = event['key'] == '0000320193__0000320193-23-000005'
    try:
        header_reuse = (REFERENCE / 'apple_20230202_index_headers.html', REFERENCE / 'sec_probe_receipt.json') if apple else None
        body = fetch_stage(directory, 'header', filing_header_url(event['cik'], event['accession']),
                           capture['header_maximum_bytes'], capture['minimum_free_bytes'], reuse=header_reuse)
        admitted = discover_exhibit(body, cik=event['cik'], accession=event['accession'], known_at=event['known_at'])
        result['admitted_header'] = admitted
        exhibit_reuse = (REFERENCE / 'apple_20230202_ex991.html', REFERENCE / 'ex991_probe_receipt.json') if apple else None
        body = fetch_stage(directory, 'exhibit', admitted['exhibit_url'],
                           capture['exhibit_maximum_bytes'], capture['minimum_free_bytes'], reuse=exhibit_reuse)
        extracted = extract_narrative(body, plain_text=admitted['exhibit_url'].lower().endswith('.txt'))
        atomic_json(directory / 'narrative.json', extracted)
        if extracted['unknown_reason']:
            result['reason'] = extracted['unknown_reason']
        else:
            result.update(status='text_ready', narrative_path=str(directory / 'narrative.json'),
                          narrative_sha256=sha(directory / 'narrative.json'), sentences=len(extracted['sentences']))
    except CaptureStop as error:
        result.update(reason=str(error), stopped_globally=True, completed_at=now())
        atomic_json(directory / 'result.json', result)
        raise
    except Exception as error:
        result.update(reason=type(error).__name__ + ': ' + str(error)[:400])
    result['completed_at'] = now()
    atomic_json(directory / 'result.json', result)
    return result


def main():
    protocol = json.loads((ROOT / 'protocol.json').read_text())
    if sha(ROOT / 'capture_manifest.json') != protocol['capture_manifest_sha256']:
        raise ValueError('Frozen manifest changed')
    events = json.loads((ROOT / 'capture_manifest.json').read_text())['events']
    if len({x['key'] for x in events}) != len(events):
        raise ValueError('Manifest must already be deduplicated')
    RUNTIME.mkdir(exist_ok=True)
    CORPUS.mkdir(exist_ok=True)
    terminal = RUNTIME / 'capture_terminal.json'
    if terminal.exists():
        raise RuntimeError('Terminal capture is sealed; no implicit retry after stop/completion')
    lock = RUNTIME / 'capture_process.json'
    # An existing lock means an operator must first reconcile its actual PID.
    with lock.open('x') as output:
        json.dump(dict(pid=os.getpid(), started_at=now(), argv=__file__,
                       protocol_sha256=sha(ROOT / 'protocol.json'),
                       script_sha256=sha(Path(__file__)),
                       native_owner_sha256=sha(ROOT.parents[1] / 'backtest/loaders/sec_earnings_text.py')), output, indent=2)
    counts = Counter()
    reasons = Counter()
    completed = 0
    status = 'running'
    started = time.monotonic()
    try:
        for event in events:
            result_path = CORPUS / event['key'] / 'result.json'
            if result_path.exists():
                result = json.loads(result_path.read_text())
                if result['event'] != event:
                    raise RuntimeError('Existing result does not admit safe continuation')
                if result.get('stopped_globally'):
                    # A separately verified explicit resume receipt is needed.
                    if result.get('reason') != 'disk_floor' or not (RUNTIME / 'resource_resume.json').exists():
                        raise RuntimeError('Provider/error stop never admits implicit retry')
                    result = process_event(event, protocol['capture'])
            else:
                result = process_event(event, protocol['capture'])
            # Archive each closed newly generated source before the next GET,
            # avoiding accumulation while retaining exact original receipts.
            for receipt_path in (CORPUS / event['key']).glob('*.receipt.json'):
                archive_new_capture(json.loads(receipt_path.read_text()), owned_directory=receipt_path.parent)
            completed += 1
            counts[result['status']] += 1
            if result.get('reason'):
                reasons[result['reason']] += 1
            atomic_json(RUNTIME / 'capture_progress.json', dict(
                status=status, pid=os.getpid(), updated_at=now(), total=len(events),
                completed=completed, unattempted=len(events)-completed,
                counts=dict(counts), reasons=dict(reasons), last_event=event['key'],
                elapsed_seconds=time.monotonic()-started, free_bytes=shutil.disk_usage(ROOT).free))
            if completed % 20 == 0:
                print(json.dumps(dict(completed=completed, total=len(events), counts=dict(counts))), flush=True)
        status = 'complete'
    except CaptureStop as error:
        status = str(error)
    except BaseException as error:
        status = 'error_' + type(error).__name__
        raise
    finally:
        actual = [json.loads(p.read_text()) for p in sorted(CORPUS.glob('*/result.json'))]
        atomic_json(terminal, dict(status=status, completed_at=now(), pid=os.getpid(),
                                  total=len(events), attempted=len(actual), unattempted=len(events)-len(actual),
                                  counts=dict(Counter(x['status'] for x in actual)),
                                  reasons=dict(Counter(x.get('reason') for x in actual if x.get('reason'))),
                                  elapsed_seconds=time.monotonic()-started,
                                  sentiment_outputs=0, factor_analysis_calls=0, native_accounts=0))
        stores = [json.loads(p.read_text()) for p in CORPUS.glob('*/*.storage.json')]
        receipt_count = len(list(CORPUS.glob('*/*.receipt.json')))
        atomic_json(RUNTIME / 'archive_terminal.json', dict(
            status='complete' if len(stores) == receipt_count else 'incomplete',
            completed_at=now(), pid=os.getpid(), files=len(stores), expected_files=receipt_count,
            stored_bytes=sum(r['stored_bytes'] for r in stores),
            original_source_bytes=sum(r['source_bytes'] for r in stores),
            all_source_receipts_unchanged=True))


if __name__ == '__main__':
    main()
