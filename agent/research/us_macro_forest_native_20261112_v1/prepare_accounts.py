"""Attach complete native model scores to preserved funded quote inputs."""

from copy import deepcopy
import csv
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, read, save, sha
from prepare_features import panel


def main():
    p = read(HERE / "protocol.json")
    screen = read(HERE / "screen_summary.json")
    item = deepcopy(read(p["parent_prepared"])["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    scores = {}
    for policy in screen["completed_models"]:
        file = (
            HERE / "runtime/models" / policy / "scores.csv" if policy != "blend" else HERE / "runtime/models/blend.csv"
        )
        scores[policy] = panel(file)
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    for frame in scores.values():
        assert frame.index.equals(dates)
    out = HERE / "runtime/inputs_recent"
    out.mkdir(exist_ok=False)
    entries = []
    extra = {k: "score_monthly_forest_blend" if k == "blend" else "score_monthly_" + k for k in scores}
    for old in yaml.safe_load(Path(item["bridge"]).read_text())["sources"]:
        symbol = old["symbol"]
        dest = out / (symbol + ".csv")
        with open(old["path"], newline="") as a, dest.open("w", newline="") as b:
            reader = csv.DictReader(a)
            assert not set(extra.values()) & set(reader.fieldnames)
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + list(extra.values()))
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                for policy, field in extra.items():
                    frame = scores[policy]
                    value = frame.at[day, symbol] if day in frame.index and symbol in frame else float("nan")
                    row[field] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(old["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(old)
        entry["path"] = str(dest)
        entry["columns"].update({v: v for v in extra.values()})
        entries.append(entry)
    bridge = out / "data_bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    schedule = pd.read_csv(item["budget_path"], float_precision="round_trip")
    for policy in p["policies"]:
        schedule[policy] = schedule["adaptive"]
    schedule.to_csv(out / "budget_schedule.csv", index=False)
    item.update(
        bridge=str(bridge),
        bridge_sha256=sha(bridge),
        base_config=str(out / "base_config.json"),
        base_config_sha256=sha(out / "base_config.json"),
        input_hashes={e["path"]: sha(e["path"]) for e in entries},
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        score_policy="baseline",
    )
    dependencies = dict(p["inputs"])
    for folder in [HERE / "runtime/features", HERE / "runtime/models"]:
        for path in folder.rglob("*"):
            if path.is_file():
                dependencies[str(path)] = sha(path)
    for name in [
        "prepare_features.py",
        "train_models.py",
        "prepare_accounts.py",
        "run_native.py",
        "signal_engine.py",
        "audit_cash.py",
        "target_audit.py",
        "common.py",
    ]:
        dependencies[str(HERE / name)] = sha(HERE / name)
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(
        out / "prepared.json",
        dict(
            cohort="recent",
            protocol_sha256=sha(HERE / "protocol.json"),
            source_and_input_hashes=dependencies,
            markets={"US": item},
            available_policies=["baseline"] + list(scores),
        ),
    )
    save(
        HERE / "policy_execution_eligibility.json",
        dict(
            available=["baseline"] + list(scores),
            blocked=[k for k in p["policies"] if k != "baseline" and k not in scores],
            blocked_model_failures=screen["failed_models"],
            no_partial_scores_or_baseline_fallback=True,
        ),
    )
    print("PREPARED_FOREST_ACCOUNTS", list(scores), flush=True)


if __name__ == "__main__":
    main()
