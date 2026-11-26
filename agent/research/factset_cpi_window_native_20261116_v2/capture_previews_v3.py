"""Capture each declared original preview once; reuse six sealed pilot sources."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from capture_catalog_v3 import capture, save, HERE


def main():
    protocol = json.loads((HERE / 'protocol.json').read_text())
    for path, digest in protocol['files'].items():
        # Native optional-layout extension is frozen separately before this run.
        if path.endswith(('factset_cpi_preview.py', 'macro_surprises.py')):
            continue
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    freeze = json.loads((HERE / 'source_implementation_freeze.json').read_text())
    for path, digest in freeze['files'].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    old = HERE.parent / 'factset_cpi_consensus_native_20261116_v1'
    pilot = json.loads((old / 'capture_results.json').read_text())
    cached = {r['source_url']: r for r in pilot['receipts']}
    entries = json.loads((HERE / 'catalog_results.json').read_text())['entries']
    receipts = []
    for entry in sorted(entries, key=lambda r: (r['reference_period'], r['source_url'])):
        existing = HERE / 'catalog' / ('preview_' + entry['reference_period'] + '.index.json')
        if existing.exists():
            row = json.loads(existing.read_text())
            assert row['source_url'] == entry['source_url']
            assert hashlib.sha256(Path(row['receipt']['path']).read_bytes()).hexdigest() == row['receipt']['sha256']
            receipts.append(row)
            continue
        if entry['source_url'] in cached:
            receipt = cached[entry['source_url']]
            assert hashlib.sha256(Path(receipt['path']).read_bytes()).hexdigest() == receipt['sha256']
            row = dict(entry, receipt=receipt, reused=True)
        else:
            receipt, _ = capture(entry['source_url'], 'preview_' + entry['reference_period'])
            row = dict(entry, receipt=receipt, reused=False)
        receipts.append(row)
        save(HERE / 'catalog' / ('preview_' + entry['reference_period'] + '.index.json'), row)
        print(entry['reference_period'], receipt.get('status'), 'reused' if row['reused'] else 'new', flush=True)
    save(HERE / 'preview_capture_results.json', dict(completed_at=datetime.now(timezone.utc).isoformat(),
        receipts=receipts, new_preview_requests=sum(not r['reused'] for r in receipts),
        reused_preview_documents=sum(r['reused'] for r in receipts), new_market_requests=0,
        new_dividend_action_requests=0))


if __name__ == '__main__':
    main()
