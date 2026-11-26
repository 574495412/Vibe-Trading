"""Input preparation only; full-cohort gate precedes any panel or economic test."""
from collections import Counter
import json
from pathlib import Path

import pandas as pd

from backtest.loaders.earnings_text_panel import admit_event_tone
from backtest.loaders.source_archive import read_capture_bytes
from src.quantlib.frozen_finbert import file_sha

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def require_complete_inputs():
    for name in ('capture_terminal.json', 'inference_terminal.json', 'archive_terminal.json'):
        path = ROOT / 'runtime' / name
        if not path.exists() or read(path)['status'] != 'complete':
            raise RuntimeError('Full frozen source corpus not complete: ' + name)
    manifest = read(ROOT / 'capture_manifest.json')
    capture = read(ROOT / 'runtime/capture_terminal.json')
    inference = read(ROOT / 'runtime/inference_terminal.json')
    if (capture['total'] != manifest['unique_events'] or capture['unattempted'] != 0
            or inference['total'] != manifest['unique_events'] or inference['unprocessed'] != 0
            or capture['attempted'] != manifest['unique_events']
            or inference['completed'] != manifest['unique_events']):
        raise ValueError('Completed source count mismatch')
    return manifest


def main():
    manifest = require_complete_inputs()
    protocol = read(ROOT / 'validation_protocol.json')
    dependencies = dict(protocol['source_dependencies'])
    for path, digest in dependencies.items():
        if file_sha(Path(path)) != digest:
            raise ValueError('Frozen source dependency changed: ' + path)
    originals = read(protocol['event_manifest'])
    parent = read(protocol['parent_prepared'])['markets']['US']
    dates = parent['calendars']['monthly']['decisions']
    symbols = pd.read_csv(protocol['price_label_path'], nrows=0, index_col=0).columns.tolist()
    clocks = read(protocol['decision_clocks'])
    mapping = {}
    for symbol, rows in originals.items():
        for row in rows:
            key = (symbol, row['decision'])
            if key in mapping:
                raise ValueError('Duplicate original event-decision cell')
            mapping[key] = row
    by_key = {event['key']: event for event in manifest['events']}
    inferences = {}
    for key, event in by_key.items():
        path = ROOT / 'runtime/sentiment' / (key + '.json')
        value = read(path)
        if value['event'] != event:
            raise ValueError('Inference event manifest mismatch')
        source_dir = ROOT / 'runtime/corpus' / key
        source_path = source_dir / 'result.json'
        if value['source_result_sha256'] != file_sha(source_path):
            raise ValueError('Source result identity mismatch')
        for receipt_path in source_dir.glob('*.receipt.json'):
            receipt = read(receipt_path)
            raw_path = Path(receipt['path'])
            read_capture_bytes(receipt)
            if receipt.get('document_sha256') and receipt['document_sha256'] != receipt['captured_bytes_sha256']:
                raise ValueError('Complete document hash mismatch')
            if raw_path.exists():
                dependencies[str(raw_path)] = receipt['captured_bytes_sha256']
            else:
                for suffix in ('.gz', '.storage.json'):
                    stored = raw_path.with_name(raw_path.name + suffix)
                    dependencies[str(stored)] = file_sha(stored)
            dependencies[str(receipt_path)] = file_sha(receipt_path)
        if value['status'] == 'scored':
            narrative = source_dir / 'narrative.json'
            if value['narrative_sha256'] != file_sha(narrative):
                raise ValueError('Scored narrative identity mismatch')
            dependencies[str(narrative)] = file_sha(narrative)
        inferences[key] = value
        dependencies[str(path)] = file_sha(path)
        dependencies[str(source_path)] = file_sha(source_path)
    snapshots = []
    reasons = Counter()
    for day in dates:
        for symbol in symbols:
            event = mapping.get((symbol, day))
            admitted = dict(score=None, reason='no_original_selected_event', historical_first_seen_certified=False)
            if event:
                key = event['issuer_cik'].zfill(10) + '__' + event['accession']
                if key not in inferences:
                    raise ValueError('Selected event omitted from frozen input corpus')
                admitted = admit_event_tone(event, inferences[key], symbol=symbol, decision_at=clocks[day]['asof'])
            snapshots.append(dict(symbol=symbol, decision=day, **admitted))
            if admitted['reason']:
                reasons[admitted['reason']] += 1
    output = ROOT / 'runtime/inputs'
    output.mkdir(exist_ok=False)
    (output / 'snapshots.json').write_text(json.dumps(snapshots, indent=2) + '\n')
    for path in [ROOT / 'validation_protocol.json', ROOT / 'registry_metadata.json',
                 ROOT / 'runtime/capture_terminal.json', ROOT / 'runtime/inference_terminal.json',
                 ROOT / 'runtime/archive_terminal.json', ROOT / 'storage_amendment.json',
                 ROOT.parents[1] / 'backtest/loaders/source_archive.py',
                 ROOT.parents[1] / 'backtest/loaders/earnings_text_panel.py'] + list(ROOT.glob('*.py')):
        dependencies[str(path)] = file_sha(path)
    receipt = dict(status='complete', snapshots=len(snapshots), symbols=len(symbols), decisions=len(dates),
                   finite=sum(s['score'] is not None for s in snapshots), reasons=dict(reasons),
                   dependencies=dependencies, native_accounts=0, factor_analysis_calls=0,
                   historical_first_seen_certified=False)
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({k: v for k, v in receipt.items() if k != 'dependencies'}), flush=True)


if __name__ == '__main__':
    main()
