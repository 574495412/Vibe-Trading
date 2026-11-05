"""Read process identity and heartbeat; collection is not research promotion."""
from datetime import datetime, timedelta, time, timezone
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def main():
    now = datetime.now(timezone.utc)
    state_path = HERE / "runtime/state.json"
    if not state_path.exists():
        print(json.dumps({"process_state": "NOT_STARTED", "promotion": "NOT_PROMOTED", "orders_enabled": False}))
        return
    state = json.loads(state_path.read_text())
    pid = state.get("pid")
    ps = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "pid=,ppid=,stat=,command="], capture_output=True, text=True)
    process = ps.stdout.strip()
    matches = ps.returncode == 0 and "observer_supervisor.py" in process and "--watch" in process
    heartbeat_age = (now - datetime.fromisoformat(state["heartbeat_utc"])).total_seconds()
    config = json.loads((HERE / "collectors.json").read_text())
    jobs = {}
    for job in config["jobs"]:
        next_slots = []
        for value in job.get("utc_times", []):
            slot = datetime.combine(now.date(), time.fromisoformat(value), tzinfo=timezone.utc)
            if slot <= now:
                slot += timedelta(days=1)
            next_slots.append(slot)
        latest = state["jobs"].get(job["id"])
        jobs[job["id"]] = {"promotion": "NOT_PROMOTED", "latest_collection": latest,
                            "next_capture_utc": min(next_slots).isoformat() if next_slots else None}
    result = {"checked_utc": now.isoformat(), "pid": pid, "matching_watch_process_alive": matches,
              "process_command": process, "state_reported": state.get("process_state"),
              "heartbeat_utc": state["heartbeat_utc"], "heartbeat_age_seconds": heartbeat_age,
              "orders_enabled": False, "promotion": "NOT_PROMOTED", "jobs": jobs,
              "limits": "Local process only; capture depends on this Mac remaining awake and connected. No broker or paper admission."}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
