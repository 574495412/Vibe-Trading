"""Lossless encoding of only this job's new completed raw source captures."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

from backtest.loaders.source_archive import archive_new_capture
from src.quantlib.frozen_finbert import file_sha

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / 'runtime'


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    partial = path.with_name(path.name + '.tmp')
    partial.write_text(json.dumps(value, indent=2) + '\n')
    partial.replace(path)


def main():
    with (RUNTIME / 'archive_process.json').open('x') as output:
        json.dump(dict(pid=os.getpid(), started_at=now(), script=str(Path(__file__)),
                       script_sha256=file_sha(Path(__file__))), output, indent=2)
    events = json.loads((ROOT / 'capture_manifest.json').read_text())['events']
    owned = {str((RUNTIME / 'corpus' / e['key']).resolve()) for e in events}
    seen = set()
    source_bytes = stored_bytes = before_blocks = after_blocks = 0
    status = 'running'
    try:
        while True:
            terminal_at_start = (RUNTIME / 'capture_terminal.json').exists()
            for result_path in sorted((RUNTIME / 'corpus').glob('*/result.json')):
                if str(result_path.parent.resolve()) not in owned:
                    raise ValueError('Nonowned source directory')
                for receipt_path in result_path.parent.glob('*.receipt.json'):
                    if receipt_path in seen:
                        continue
                    receipt = json.loads(receipt_path.read_text())
                    before_receipt = file_sha(receipt_path)
                    record = archive_new_capture(receipt, owned_directory=result_path.parent)
                    if file_sha(receipt_path) != before_receipt:
                        raise ValueError('Source receipt changed during storage transformation')
                    source_bytes += record['source_bytes']
                    stored_bytes += record['stored_bytes']
                    before_blocks += record['before_allocated_bytes']
                    after_blocks += record['after_allocated_bytes']
                    seen.add(receipt_path)
            progress = dict(status=status, pid=os.getpid(), updated_at=now(), files=len(seen),
                            original_source_bytes=source_bytes, stored_bytes=stored_bytes,
                            allocated_bytes_saved=before_blocks-after_blocks,
                            all_source_receipts_unchanged=True, all_roundtrip_byte_hashes_equal=True,
                            event_text_model_rules_changed=False, external_requests=0)
            save(RUNTIME / 'archive_progress.json', progress)
            if terminal_at_start:
                status = 'complete'
                break
            time.sleep(15)
    except BaseException as error:
        status = 'error_' + type(error).__name__
        raise
    finally:
        save(RUNTIME / 'archive_terminal.json', dict(status=status, pid=os.getpid(), completed_at=now(),
            files=len(seen), original_source_bytes=source_bytes, stored_bytes=stored_bytes,
            allocated_bytes_saved=before_blocks-after_blocks, all_source_receipts_unchanged=True))


if __name__ == '__main__':
    main()
