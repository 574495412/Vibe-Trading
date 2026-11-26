"""One finite, source-pinned historical pipeline after its parent truly finishes."""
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
RUNTIME = HERE / "runtime"


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    partial = path.with_suffix(path.suffix + ".tmp")
    partial.write_text(json.dumps(data, indent=2) + "\n")
    partial.replace(path)


def observe_parent(parent):
    terminal = parent / "runtime/pipeline_terminal.json"
    if terminal.exists():
        value = read(terminal)
        return dict(status="complete" if value["status"] == "finished_native_study_pending_review"
                    else "stopped", actual_terminal=value)
    process = read(parent / "runtime/pipeline_process.json")
    observed = subprocess.run(["ps", "-p", str(int(process["pid"])), "-o", "command="],
                              capture_output=True, text=True)
    alive = observed.returncode == 0 and str(parent / "advance_when_ready.py") in observed.stdout
    return dict(status="live" if alive else "not_observed", pid=process["pid"],
                actual_command=observed.stdout.strip())


def main():
    validation = read(HERE / "validation_protocol.json")
    parent = Path(validation["parent_text_study"])
    project = HERE.parents[2]
    parent_owners = read(parent / "runtime/pipeline_process.json")["owner_source_hashes"]
    owners = {**parent_owners, **{str(p): file_sha(p) for p in list(HERE.glob("*.py")) + [project / n for n in (
        "agent/backtest/loaders/sec_earnings_sequence.py", "agent/backtest/loaders/earnings_tone_change.py",
        "agent/backtest/loaders/sec_nt_filings.py", "agent/backtest/loaders/sec_material_agreements.py",
        "agent/src/factors/zoo/core/earnings_tone_change.py")]}}
    record = dict(pid=os.getpid(), started_at=now(), script=str(Path(__file__)),
                  interpreter=sys.executable, owner_source_hashes=owners,
                  validation_protocol_sha256=file_sha(HERE / "validation_protocol.json"))
    with (RUNTIME / "pipeline_process.json").open("x") as output:
        json.dump(record, output, indent=2)
    status, stages, missing = "waiting_for_complete_parent", [], 0
    try:
        while True:
            observed = observe_parent(parent)
            save(RUNTIME / "pipeline_progress.json", dict(status=status, updated_at=now(),
                 pid=os.getpid(), observed_parent=observed, stages=stages))
            if observed["status"] == "stopped":
                status = "stopped_parent_native_pipeline"
                return
            if observed["status"] == "complete":
                from build_inputs import require_complete_inputs
                require_complete_inputs()
                break
            missing = missing + 1 if observed["status"] == "not_observed" else 0
            if missing >= 3:
                status = "stopped_parent_process_missing"
                return
            time.sleep(15)
        for arguments in [["build_inputs.py"], ["prepare.py"],
                          ["run_native.py", "--prepared", "inputs_recent", "--batch", "accounts_v1", "--markets", "US"],
                          ["evaluate.py"]]:
            for path, digest in owners.items():
                if file_sha(Path(path)) != digest:
                    raise ValueError("Frozen native source drift: " + path)
            if file_sha(HERE / "validation_protocol.json") != record["validation_protocol_sha256"]:
                raise ValueError("Frozen financial validation contract drift")
            if shutil.disk_usage(HERE).free < int(3.5 * 1024**3):
                status = "stopped_resource_floor_before_" + arguments[0]
                return
            status = "running_" + arguments[0]
            stage = dict(name=arguments[0], started_at=now(),
                         command=[sys.executable, str(HERE / arguments[0]), *arguments[1:]],
                         log=str(HERE / ("automatic_" + arguments[0].replace(".py", "") + ".log")))
            with open(stage["log"], "x") as output:
                child = subprocess.Popen(stage["command"], stdout=output, stderr=subprocess.STDOUT,
                    cwd=project, env=dict(os.environ, PYTHONPATH=str(project / "agent")))
                stage["pid"] = child.pid
                stages.append(stage)
                save(RUNTIME / "pipeline_progress.json", dict(status=status, updated_at=now(),
                     pid=os.getpid(), stages=stages, child_pid=child.pid))
                code = child.wait()
            stage.update(exit_code=code, completed_at=now())
            if code != 0:
                status = "failed_" + arguments[0]
                return
        status = "finished_native_study_pending_review"
    except BaseException as error:
        status = "error_" + type(error).__name__
        raise
    finally:
        save(RUNTIME / "pipeline_terminal.json", dict(status=status, completed_at=now(),
             pid=os.getpid(), stages=stages, orders_submitted=0, services_changed=0, goal_complete=False))


if __name__ == "__main__":
    main()
