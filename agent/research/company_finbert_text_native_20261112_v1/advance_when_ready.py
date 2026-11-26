"""Advance the frozen study only after verified complete input jobs.

Each financial stage uses a fresh root-project interpreter subprocess. This is
local historical research only; the native batch database is isolated.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from src.quantlib.frozen_finbert import file_sha

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / 'runtime'


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    partial = path.with_name(path.name + '.tmp')
    partial.write_text(json.dumps(value, indent=2) + '\n')
    partial.replace(path)


def source_state(runtime):
    """Authoritative terminal status or currently verified PID/command."""
    statuses = {}
    for prefix, script in [('capture', 'capture_corpus.py'), ('inference', 'score_corpus.py')]:
        terminal = runtime / (prefix + '_terminal.json')
        if terminal.exists():
            value = json.loads(terminal.read_text())
            statuses[prefix] = dict(status=value['status'], terminal=str(terminal))
            if value['status'] != 'complete':
                return 'input_failed', statuses
            continue
        process = json.loads((runtime / (prefix + '_process.json')).read_text())
        observed = subprocess.run(['ps', '-p', str(int(process['pid'])), '-o', 'command='],
                                  capture_output=True, text=True)
        alive = observed.returncode == 0 and script in observed.stdout
        # A disappearance does not restart anything. Recheck on the next poll
        # to allow the owner's final terminal write before declaring failure.
        statuses[prefix] = dict(status='live' if alive else 'not_observed', pid=process['pid'],
                                actual_command=observed.stdout.strip())
    return ('complete' if all(v['status'] == 'complete' for v in statuses.values()) else 'waiting'), statuses


def main():
    project = HERE.parents[2]
    owners = list(HERE.glob('*.py')) + [project / name for name in (
        'agent/src/factors/registry.py', 'agent/src/factors/zoo/core/earnings_text_tone.py',
        'agent/src/quantlib/combination.py', 'agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/backtest_tool.py', 'agent/src/tools/autopilot_tool.py',
        'agent/backtest/runner.py', 'agent/backtest/engines/global_equity.py',
        'agent/backtest/engines/us_cash_account.py', 'agent/backtest/loaders/local_loader.py',
        'agent/research/topk_dropout_native_20261106_v1/filing_response.py')]
    process = dict(pid=os.getpid(), started_at=now(), script=str(Path(__file__)),
        script_sha256=file_sha(Path(__file__)), interpreter=sys.executable,
        owner_source_hashes={str(p): file_sha(p) for p in owners},
        validation_protocol_sha256=file_sha(HERE / 'validation_protocol.json'))
    with (RUNTIME / 'pipeline_process.json').open('x') as output:
        json.dump(process, output, indent=2)
    status = 'waiting_for_complete_inputs'
    missing_polls = 0
    stages = []
    try:
        while True:
            state, jobs = source_state(RUNTIME)
            save(RUNTIME / 'pipeline_progress.json', dict(status=status, updated_at=now(),
                pid=os.getpid(), observed_source_jobs=jobs, stages=stages))
            if state == 'input_failed':
                status = 'stopped_incomplete_inputs'
                return
            if state == 'complete':
                from build_inputs import require_complete_inputs
                require_complete_inputs()
                break
            missing_polls = missing_polls+1 if any(j['status']=='not_observed' for j in jobs.values()) else 0
            if missing_polls >= 3:
                status = 'stopped_source_process_missing'
                return
            time.sleep(15)
        stages_to_run = [
            ['build_inputs.py'], ['prepare.py'],
            ['run_native.py', '--prepared', 'inputs_recent', '--batch', 'accounts_v1', '--markets', 'US'],
            ['evaluate.py'],
        ]
        for arguments in stages_to_run:
            for path, digest in process['owner_source_hashes'].items():
                if file_sha(Path(path)) != digest:
                    raise ValueError('Native research source drift: ' + path)
            if shutil.disk_usage(HERE).free < int(3.5 * 1024**3):
                status = 'stopped_resource_floor_before_' + arguments[0]
                return
            if file_sha(HERE / 'validation_protocol.json') != process['validation_protocol_sha256']:
                raise ValueError('Frozen validation contract drift')
            command = [sys.executable, str(HERE / arguments[0]), *arguments[1:]]
            stage = dict(name=arguments[0], command=command, started_at=now(),
                         log=str(HERE / ('automatic_' + arguments[0].replace('.py', '') + '.log')))
            status = 'running_' + arguments[0]
            with open(stage['log'], 'x') as output:
                child = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT,
                    cwd=HERE.parents[2], env=dict(os.environ, PYTHONPATH=str(HERE.parents[1])))
                stage['pid'] = child.pid
                stages.append(stage)
                save(RUNTIME / 'pipeline_progress.json', dict(status=status, updated_at=now(),
                    pid=os.getpid(), stages=stages, child_pid=child.pid))
                code = child.wait()
            stage.update(exit_code=code, completed_at=now())
            if code != 0:
                status = 'failed_' + arguments[0]
                return
        status = 'finished_native_study_pending_review'
    except BaseException as error:
        status = 'error_' + type(error).__name__
        raise
    finally:
        save(RUNTIME / 'pipeline_terminal.json', dict(status=status, completed_at=now(), pid=os.getpid(),
            stages=stages, results_path=str(HERE / 'results.json') if (HERE / 'results.json').exists() else None,
            goal_complete=False, orders_submitted=0, services_changed=0))


if __name__ == '__main__':
    main()
