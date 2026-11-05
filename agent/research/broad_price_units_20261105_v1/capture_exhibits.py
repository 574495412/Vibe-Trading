"""Capture same-accession original exhibits with the existing bounded transport."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from .inventory import HERE, read, save, sha
from .capture_filings import one


def run():
    plan = read(HERE / 'exhibit_capture_plan.json')
    save(HERE / 'exhibit_capture_implementation.json', {'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'transport_sha256': sha(HERE / 'capture_filings.py'),
        'plan_sha256': sha(HERE / 'exhibit_capture_plan.json')})
    results, failures = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(one, key, job): key for key, job in plan['jobs'].items()}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as exc:
                failures.append({'key': futures[future], 'error': str(exc)})
            if (len(results) + len(failures)) % 100 == 0:
                print({'finished': len(results), 'failures': len(failures), 'total': len(futures)}, flush=True)
    save(HERE / 'exhibit_capture_summary.json', {'finished_at_utc': datetime.now(timezone.utc).isoformat(),
        'results': results, 'hard_failures': failures, 'plan_sha256': sha(HERE / 'exhibit_capture_plan.json'),
        'orders_enabled': False})
    print({'captured': sum(r['status'] == 'CAPTURED' for r in results),
        'unavailable': [r['key'] for r in results if r['status'] != 'CAPTURED'], 'hard_failures': failures})


if __name__ == '__main__':
    run()
