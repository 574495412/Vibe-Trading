"""Seal completed native evidence, without changing any account or source."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess

from common import HERE, ROOT, read, save, sha


def main():
    destination = HERE / "evidence_manifest.json"
    assert not destination.exists(), "Preserve sealed study"
    result = read(HERE / "results.json")
    assert result["native_attempts"] == result["actual_successful_native_accounts"] == result["actual_initial_bench_rows"] == 6
    assert result["selected_new_candidate"] is None and not result["goal_complete"]
    assert len(result["matched_baseline_checks"]) == 2 and result["isolated_artifacts_disabled"] == 6
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    for path, digest in prep["source_and_input_hashes"].items():
        assert sha(path) == digest, path
    for path, digest in prep["markets"]["US"]["input_hashes"].items():
        assert sha(path) == digest, path
    tests = read(HERE / "test_receipt.json")
    assert tests["owner_sha256"] == sha(ROOT / "agent/backtest/loaders/alfred_policy_uncertainty.py")
    assert tests["tests_sha256"] == sha(ROOT / "agent/tests/test_alfred_policy_uncertainty.py")
    out = HERE / "runtime/accounts_v1"
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        benches = [dict(r) for r in connection.execute("SELECT * FROM bench_history ORDER BY artifact_id")]
        assert len(benches) == 6 and all(r["bench_type"] == "initial" for r in benches)
    save(HERE / "final_bench_readback.json", benches)
    files = sorted(p for p in HERE.rglob("*") if p.is_file() and p != destination
                   and "__pycache__" not in p.parts and "matplotlib" not in p.parts)
    digests, cache = {}, {}
    for path in files:
        stat = path.stat()
        key = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if key not in cache:
            cache[key] = sha(path)
        digests[str(path)] = cache[key]
    save(destination, dict(
        sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        local_project_version="0.1.18 plus explicitly local native extensions",
        files=digests, native_owner_hashes=read(out / "batch_manifest.json")["source_hashes"],
        prepared_dependencies=prep["source_and_input_hashes"], original_inputs=prep["markets"]["US"]["input_hashes"],
        actual_native_accounts=6, actual_sqlite_initial_benches=6, isolated_artifacts_disabled=6,
        failed_economic_hypothesis_retained=True, new_registry_definitions=0, native_factor_analysis_calls=0,
        goal_complete=False, independent_oos=False, production_eligible=False,
        orders_submitted=0, services_changed=0))
    print("SEALED_EPU_NATIVE_REJECTION", len(files), "files;6actualnativeaccounts/benches")


if __name__ == "__main__":
    main()
