"""One bounded retry of failed public originals, keeping all earlier responses."""
from datetime import datetime, timezone
import time
import requests
from .inventory import HERE, read, save, sha


def run():
    summary = read(HERE / 'exhibit_capture_summary.json')
    failed = [r for r in summary['results'] if r['status'] != 'CAPTURED']
    save(HERE / 'exhibit_retry_plan.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'failed_keys': [r['key'] for r in failed], 'attempt_limit': 1,
        'source_summary_sha256': sha(HERE / 'exhibit_capture_summary.json'), 'code_sha256': sha(__file__)})
    folder = HERE / 'exhibit_retry'
    folder.mkdir(exist_ok=False)
    rows = []
    for old in failed:
        time.sleep(.5)
        response = requests.get(old['url'], headers={'User-Agent': 'Vibe-Trading public research research@example.com'}, timeout=(15, 60))
        path = folder / (old['key'] + '.html')
        with path.open('xb') as f:
            f.write(response.content)
        record = dict(old, file=str(path), sha256=sha(path), bytes=len(response.content),
            http_status=response.status_code, captured_at_utc=datetime.now(timezone.utc).isoformat(),
            status='CAPTURED' if response.status_code == 200 else 'UNAVAILABLE',
            original_failed_file=old['file'], original_failed_sha256=old['sha256'], error=None)
        save(folder / (old['key'] + '.receipt.json'), record)
        rows.append(record)
    save(HERE / 'exhibit_retry_summary.json', {'results': rows, 'orders_enabled': False})
    print({r['key']: r['http_status'] for r in rows})


if __name__ == '__main__':
    run()
