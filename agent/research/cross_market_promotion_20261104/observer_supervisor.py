"""Run public collectors and optionally local research validation accounts.

This is data observation, not paper promotion or a broker scheduler. Successful
process exit is recorded as collection success only. Each producer owns its
data-quality, decision-time and strategy semantics.
"""
from __future__ import annotations

import argparse
from datetime import datetime, time as clock_time, timedelta, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

HERE = Path(__file__).resolve().parent


def utc_now():
    return datetime.now(timezone.utc)


def load_config(path):
    config = json.loads(path.read_text())
    if config.get("mode") not in {"research_observation_only", "research_validation_only"} or config.get("orders_enabled") is not False:
        raise ValueError("only an explicitly order-disabled observation configuration is accepted")
    jobs = config["jobs"]
    ids = [j["id"] for j in jobs]
    if not jobs or len(ids) != len(set(ids)):
        raise ValueError("collector IDs must be nonempty and unique")
    preceding = set()
    for job in jobs:
        if not job["argv"] or not all(isinstance(v, str) and v for v in job["argv"]):
            raise ValueError("collector argv must be an explicit string list")
        if not Path(job["cwd"]).is_dir() or job["interval_seconds"] < 60:
            raise ValueError("invalid collector working directory or interval")
        if not 1 <= job["timeout_seconds"] <= 600:
            raise ValueError("collector timeout must be bounded")
        for value in job.get("utc_times", []):
            if clock_time.fromisoformat(value).tzinfo is not None:
                raise ValueError("utc_times must be UTC wall clock times without an offset")
        if set(job.get('after_jobs', [])) - preceding:
            raise ValueError('after_jobs must name preceding jobs for immediate same-cycle dispatch')
        if 'deadline_window_seconds' in job:
            if not job.get('utc_times') or not 1 <= job['deadline_window_seconds'] <= 600:
                raise ValueError('deadline window requires scheduled UTC times and a bounded duration')
        preceding.add(job['id'])
    return config


def is_due(job, previous, now):
    if job.get("utc_times"):
        now = now.astimezone(timezone.utc)
        for value in job["utc_times"]:
            slot = datetime.combine(now.date(), clock_time.fromisoformat(value), tzinfo=timezone.utc)
            if not 0 <= (now - slot).total_seconds() <= job.get("start_grace_seconds", 45):
                continue
            if previous and datetime.fromisoformat(previous["started_at_utc"]) >= slot:
                # Never repeatedly consume a decision slot; the producer reports
                # any failed/missed observation rather than silently backfilling.
                continue
            return True
        return False
    if not previous:
        return True
    interval = job["interval_seconds"] if previous["success"] else min(900, job["interval_seconds"])
    return (now - datetime.fromisoformat(previous["finished_at_utc"])).total_seconds() >= interval


def run_job(job, output):
    started = utc_now()
    stamp = started.strftime("%Y%m%dT%H%M%S.%fZ")
    log = output / f"{job['id']}-{stamp}.log"
    result = {"collector": job["id"], "started_at_utc": started.isoformat(),
              "success": False, "exit_code": None, "log": str(log),
              "meaning": ("local paper model step; not economic admission or real execution" if job.get('kind')=='local_paper'
                          else "collection process only; not factor or strategy validation")}
    with log.open("xb") as f:
        try:
            argv = [v.replace("{utc_stamp}", stamp) for v in job["argv"]]
            completed = subprocess.run(argv, cwd=job["cwd"], stdout=f,
                                       stderr=subprocess.STDOUT, timeout=job["timeout_seconds"],
                                       check=False, env={**os.environ, "PYTHONUNBUFFERED": "1"})
            result.update(exit_code=completed.returncode, success=completed.returncode == 0)
        except subprocess.TimeoutExpired:
            result["error"] = "collector_timeout"
        except OSError as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
    result["finished_at_utc"] = utc_now().isoformat()
    result["log_sha256"] = hashlib.sha256(log.read_bytes()).hexdigest()
    return result


def should_run(job, previous, now, triggered, force=False):
    return force or bool(triggered.intersection(job.get('after_jobs', []))) or is_due(job, previous, now)


def defer_for_deadline(job, jobs, now, triggered):
    """Do not begin unrelated bounded work that could overlap a reserved slot.

    This is scheduling headroom, not a guarantee against network/process delay.
    Once the producer ran in this cycle, its dependency chain may run immediately.
    """
    now = now.astimezone(timezone.utc)
    for critical in jobs:
        duration = critical.get('deadline_window_seconds')
        if not duration or job['id'] == critical['id']:
            continue
        if critical['id'] in triggered and triggered.intersection(job.get('after_jobs', [])):
            continue
        for offset in (0, 1):
            for value in critical['utc_times']:
                slot = datetime.combine(now.date() + timedelta(days=offset), clock_time.fromisoformat(value), tzinfo=timezone.utc)
                if now <= slot + timedelta(seconds=duration) and now + timedelta(seconds=job['timeout_seconds'] + 2) >= slot:
                    return True
    return False


def poll_delay(jobs, now):
    """Wake by the next scheduled slot instead of always adding 30 seconds."""
    now = now.astimezone(timezone.utc)
    delay = 30.0
    for job in jobs:
        for value in job.get('utc_times', []):
            slot = datetime.combine(now.date(), clock_time.fromisoformat(value), tzinfo=timezone.utc)
            if slot <= now:
                slot += timedelta(days=1)
            delay = min(delay, (slot - now).total_seconds())
    return max(1.0, delay)


def save_state(path, state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=HERE / "collectors.json")
    parser.add_argument("--output", type=Path, default=HERE / "runtime")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--force", action="store_true", help="run each collector once regardless of last run")
    args = parser.parse_args()
    config = load_config(args.config)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "supervisor.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state_path = args.output / "state.json"
        state = json.loads(state_path.read_text()) if state_path.exists() else {"jobs": {}}
        state.update(pid=os.getpid(), mode=config["mode"], orders_enabled=False,
                     promotion="NOT_PROMOTED", started_at_utc=utc_now().isoformat(),
                     config_sha256=hashlib.sha256(args.config.read_bytes()).hexdigest())
        state.pop("stopped_at_utc", None)
        stopped = False
        def stop(signum, frame):
            nonlocal stopped
            stopped = True
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        first = True
        while not stopped:
            state["heartbeat_utc"] = utc_now().isoformat()
            state["process_state"] = "running"
            save_state(state_path, state)
            triggered = set()
            for job in config["jobs"]:
                if stopped:
                    break
                now = utc_now()
                force = args.force and first
                if should_run(job, state['jobs'].get(job['id']), now, triggered, force) and (force or not defer_for_deadline(job, config['jobs'], now, triggered)):
                    result = run_job(job, args.output)
                    triggered.add(job['id'])
                    with (args.output / "events.jsonl").open("a") as f:
                        f.write(json.dumps(result) + "\n")
                    state["jobs"][job["id"]] = result
                    state["heartbeat_utc"] = utc_now().isoformat()
                    save_state(state_path, state)
                    print(json.dumps(result), flush=True)
            first = False
            if not args.watch:
                break
            for _ in range(math.ceil(poll_delay(config['jobs'], utc_now()))):
                if stopped:
                    break
                time.sleep(1)
        state["process_state"] = "stopped"
        state["stopped_at_utc"] = utc_now().isoformat()
        save_state(state_path, state)
        if not args.watch and any(not r["success"] for r in state["jobs"].values()):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
