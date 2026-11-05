"""Bounded SEC original capture; reuse hash-verified originals already local."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
import requests
from .inventory import HERE, LIFE, read, save, sha

LOCK = threading.Lock()
NEXT = 0.


def one(key, job):
    global NEXT
    folder = HERE / 'filings'
    folder.mkdir(exist_ok=True)
    target = folder / (key + '.html')
    receipt_path = folder / (key + '.receipt.json')
    if receipt_path.exists():
        record = read(receipt_path)
        if sha(record['file']) != record['sha256'] or record['url'] != job['url']:
            raise ValueError('Capture changed')
        return record
    prior = LIFE / 'legal_filings' / (key + '.receipt.json')
    if prior.exists():
        receipt = read(prior)
        if receipt['url'] == job['url'] and receipt['http_status'] == 200 and sha(receipt['file']) == receipt['sha256']:
            with target.open('xb') as f:
                f.write(Path(receipt['file']).read_bytes())
            record = dict(receipt, file=str(target), original_body_file=receipt['file'],
                event_keys=job['event_keys'], reuse_existing_original=True,
                original_receipt_file=str(prior), original_receipt_sha256=sha(prior))
            save(receipt_path, record)
            return record
    with LOCK:
        delay = max(0., NEXT - time.monotonic())
        if delay:
            time.sleep(delay)
        NEXT = time.monotonic() + .4
    start = datetime.now(timezone.utc).isoformat()
    error = None
    try:
        response = requests.get(job['url'], headers={'User-Agent': 'Vibe-Trading public research research@example.com'}, timeout=(15, 60))
        body, status = response.content, response.status_code
    except requests.RequestException as exc:
        body, status, error = b'', None, str(exc)
    with target.open('xb') as f:
        f.write(body)
    record = {'key': key, 'url': job['url'], 'file': str(target), 'sha256': sha(target),
        'http_status': status, 'bytes': len(body), 'started_at_utc': start,
        'captured_at_utc': datetime.now(timezone.utc).isoformat(), 'error': error,
        'labels': job['labels'], 'event_keys': job['event_keys'], 'filing': job['filing'],
        'reuse_existing_original': False, 'status': 'CAPTURED' if status == 200 else 'UNAVAILABLE'}
    save(receipt_path, record)
    return record


def run():
    plan = read(HERE / 'filing_capture_plan.json')
    for path, expected in plan['source_files'].items():
        if sha(path) != expected:
            raise ValueError('Filing metadata changed')
    save(HERE / 'capture_implementation.json', {'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'plan_sha256': sha(HERE / 'filing_capture_plan.json')})
    results, failures = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(one, key, job): key for key, job in plan['jobs'].items()}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as exc:
                failures.append({'key': futures[future], 'error': str(exc)})
            if (len(results) + len(failures)) % 50 == 0:
                print({'finished': len(results), 'failures': len(failures), 'total': len(futures)}, flush=True)
    save(HERE / 'filing_capture_summary.json', {'finished_at_utc': datetime.now(timezone.utc).isoformat(),
        'results': results, 'hard_failures': failures, 'plan_sha256': sha(HERE / 'filing_capture_plan.json'),
        'orders_enabled': False})
    print({'captured': sum(r['status'] == 'CAPTURED' for r in results),
        'reused': sum(r['reuse_existing_original'] for r in results),
        'unavailable': [r['key'] for r in results if r['status'] != 'CAPTURED'], 'hard_failures': failures})


if __name__ == '__main__':
    run()
