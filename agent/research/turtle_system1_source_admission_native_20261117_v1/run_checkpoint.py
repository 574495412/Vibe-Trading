"""Capture real subprocess exit and seal this source-only checkpoint."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                      allow_nan=False) + '\n')


def main():
    assert not (HERE / 'execution_freeze.json').exists()
    protocol = json.loads((HERE / 'protocol.json').read_text())
    watched = [ROOT / 'agent/src/quantlib/turtle_system2.py',
        ROOT / 'agent/src/quantlib/turtle_system2.md',
        ROOT / 'agent/backtest/engines/cash_unit_orders.py',
        ROOT / 'agent/backtest/engines/cash_day_orders.py',
        ROOT / 'agent/src/tools/doc_reader_tool.py',
        ROOT / 'agent/src/skills/factor-research/SKILL.md',
        ROOT / 'agent/src/skills/strategy-dev-manager/SKILL.md',
        Path(protocol['source_primary']['existing_path']),
        Path(protocol['old_System2']['protocol_path']),
        ROOT / 'agent/research/turtle_quote_reference_native_20261114_v3/seal.json',
        ROOT / 'agent/research/turtle_system2_native_20261114_v1/protocol.json',
        ROOT / 'agent/research/turtle_source_native_20261114_v1/rule_card.json']
    freeze = dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_new_source_capture_and_synthetic_checks=True,
        before_any_proposed_feature_or_account=True,
        protocol_sha256=sha(HERE / 'protocol.json'),
        implementation={str(p): sha(p) for p in [HERE / 'checkpoint.py', HERE / 'run_checkpoint.py']},
        old_owners_and_evidence={str(p): sha(p) for p in watched})
    save('execution_freeze.json', freeze)
    start = datetime.now(timezone.utc).isoformat()
    with (HERE / 'run.log').open('w') as output:
        completed = subprocess.run([sys.executable, str(HERE / 'checkpoint.py')],
            cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, check=False)
    save('actual_exit_receipt.json', dict(command=[sys.executable, str(HERE / 'checkpoint.py')],
        started_at=start, ended_at=datetime.now(timezone.utc).isoformat(),
        exit_code=completed.returncode, log_path=str(HERE / 'run.log'),
        log_sha256=sha(HERE / 'run.log')))
    if completed.returncode:
        print((HERE / 'run.log').read_text(), flush=True)
        return completed.returncode
    result = json.loads((HERE / 'results.json').read_text())
    assert result['actual_accounts'] == result['actual_initial_benches'] == 0
    assert result['calendar_CAGR'] is None and result['maximum_drawdown'] is None
    assert not result['goal_complete'] and not result['old_System2_target_eligible']
    for key in ['old_owners_and_evidence', 'implementation']:
        for path, digest in freeze[key].items():
            assert sha(path) == digest, path
    assert sha(HERE / 'protocol.json') == freeze['protocol_sha256']
    manifest = {str(p.relative_to(HERE)): dict(bytes=p.stat().st_size, sha256=sha(p))
                for p in sorted(HERE.rglob('*')) if p.is_file()
                and p.name not in {'evidence_manifest.json', 'seal.json'}}
    save('evidence_manifest.json', dict(files=manifest, logical_bytes=sum(v['bytes'] for v in manifest.values()),
        primary_PDF_reference_only=protocol['source_primary']['existing_path'],
        old_files_verified_unchanged=len(watched), goal_complete=False))
    check = json.loads((HERE / 'evidence_manifest.json').read_text())
    for name, entry in check['files'].items():
        assert sha(HERE / name) == entry['sha256'], name
    save('seal.json', dict(status='SEALED_SOURCE_ADMISSION_UNKNOWN',
        execution_exit_code=completed.returncode, files_in_manifest=len(manifest),
        logical_bytes=sum(v['bytes'] for v in manifest.values()),
        manifest_sha256=sha(HERE / 'evidence_manifest.json'),
        actual_source_GET_calls=result['actual_source_GET_calls'],
        actual_native_DocReader_calls=result['actual_native_DocReader_calls'],
        synthetic_cases=result['synthetic_cases'], actual_accounts=0, actual_initial_benches=0,
        calendar_CAGR=None, maximum_drawdown=None, old_System2_target_eligible=False,
        goal_complete=False))
    print(json.dumps(dict(status='SEALED_SOURCE_ADMISSION_UNKNOWN', exit_code=completed.returncode,
        GET_calls=result['actual_source_GET_calls'], DocReader_calls=result['actual_native_DocReader_calls'],
        synthetic_cases=3, accounts=0, benches=0, files=len(manifest), goal_complete=False)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
