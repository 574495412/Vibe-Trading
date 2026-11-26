"""One explicit disk-only resume; preserve the complete failed attempt history."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess

from src.quantlib.frozen_finbert import file_sha

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / 'runtime'


def main():
    terminal = json.loads((RUNTIME / 'capture_terminal.json').read_text())
    if terminal['status'] != 'disk_floor':
        raise ValueError('Only a resource stop is resumable;provider denial/error is not')
    if shutil.disk_usage(ROOT).free < 4 * 1024**3:
        raise ValueError('Require4GiB verified free before this explicit resume')
    for name in ['capture_process.json', 'inference_process.json', 'archive_process.json']:
        process = json.loads((RUNTIME / name).read_text())
        alive = subprocess.run(['ps', '-p', str(process['pid']), '-o', 'command='], capture_output=True, text=True)
        if alive.returncode == 0:
            raise RuntimeError('Prior PID is still present;do not overlap writers')
    source_rows = [json.loads(p.read_text()) for p in (RUNTIME / 'corpus').glob('*/result.json')]
    resource_rows = [r for r in source_rows if r.get('stopped_globally')]
    if len(resource_rows) != 1 or resource_rows[0].get('reason') != 'disk_floor':
        raise ValueError('Exact sole resource-stop result required')
    stopped_dir = RUNTIME / 'corpus' / resource_rows[0]['event']['key']
    if sorted(p.name for p in stopped_dir.iterdir()) != ['result.json']:
        raise ValueError('Interrupted resource event must have made zero network captures')
    archive = RUNTIME / 'attempt1_disk_floor'
    archive.mkdir(exist_ok=False)
    preserved = {}
    for prefix in ['capture', 'inference', 'archive']:
        for suffix in ['process', 'progress', 'terminal']:
            path = RUNTIME / (prefix + '_' + suffix + '.json')
            if path.exists():
                preserved[str(path)] = file_sha(path)
                path.rename(archive / path.name)
    (RUNTIME / 'sentiment').rename(archive / 'sentiment')
    record = dict(at=datetime.now(timezone.utc).isoformat(),
        reason='explicit resource-only restart after byte-exact lossless archive;no provider denial',
        history_directory=str(archive), preserved_state_hashes=preserved,
        original_terminal=terminal, original_known_source_results_reused=len(source_rows)-1,
        interrupted_zero_request_event=resource_rows[0]['event']['key'],
        original_source_receipts_unchanged=True, signs_windows_weights_costs_universe_changed=False,
        classifier_outputs_will_be_recomputed_without_crossdocument_mixing=True,
        native_accounts=0, factor_analysis_calls=0)
    with (RUNTIME / 'resource_resume.json').open('x') as output:
        json.dump(record, output, indent=2)
        output.write('\n')
    print(json.dumps(record), flush=True)


if __name__ == '__main__':
    main()
