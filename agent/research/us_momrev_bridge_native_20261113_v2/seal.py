"""Seal stable research artifacts; retain the original SQLite byte-custody gap."""

from datetime import datetime, timezone
import sqlite3
import subprocess

from common import HERE, ROOT, read, save, sha


def main():
    destination = HERE / "evidence_manifest.json"
    assert not destination.exists(), "Preserve the existing seal"
    result = read(HERE / "results.json")
    assert result["actual_successful_native_accounts"] == result["actual_initial_bench_rows"] == 6
    assert result["selected_new_candidate"] is None and not result["goal_complete"]
    assert result["isolated_artifacts_disabled"] == 7
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    dependencies = dict(prep["source_and_input_hashes"])
    dependencies.update(prep["markets"]["US"]["input_hashes"])
    for path, digest in dependencies.items():
        assert sha(path) == digest, path
    custody = read(HERE / "sqlite_custody_reconciliation.json")
    assert custody["original_non_SQLite_files_verified"] == 696
    for snapshot in custody["canonical_snapshots"]:
        assert sha(snapshot["path"]) == snapshot["sha256"]
        with sqlite3.connect("file:" + snapshot["path"] + "?mode=ro&immutable=1", uri=True) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0] == snapshot["actual_benches"]
            assert db.execute("SELECT status,count(*) FROM artifacts GROUP BY status").fetchall() == [("disabled", 7)]
    save(HERE / "final_status.json", dict(
        status="completed_rejected_and_shared_support_duplicate",
        corrected_complete_native_accounts=6, actual_sqlite_initial_benches=6,
        original_input_failures_retained=6, unique_native_factor_analysis_calls=15,
        additional_factor_analysis_calls_in_v2=0, new_valid_independent_alphas=0,
        isolated_v2_clones_disabled=7, source_positive_predictive_gate=False,
        target_50_25_passed=False, goal_complete=False, independent_oos=False,
        original_sqlite_physical_byte_custody_gap_retained=True,
    ))
    excluded = {"strategy_store.db", "strategy_store.db-wal", "strategy_store.db-shm"}
    files, cache = {}, {}
    for path in sorted(HERE.rglob("*")):
        if (not path.is_file() or path == destination or path.name in excluded
                or "__pycache__" in path.parts or "matplotlib" in path.parts):
            continue
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if identity not in cache:
            cache[identity] = sha(path)
        files[str(path)] = cache[identity]
    manifest = dict(
        sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        local_project_version="0.1.18 plus explicitly local native extensions",
        files=files, prepared_dependencies=dependencies,
        original_manifest_retained=True, original_sqlite_byte_custody_gap=custody,
        excluded_mutable_sqlite_names=sorted(excluded),
        actual_native_accounts=6, actual_sqlite_initial_benches=6,
        unique_factor_analysis_calls=15, new_valid_independent_alphas=0,
        goal_complete=False, production_eligible=False,
        orders_submitted=0, services_changed=0,
    )
    save(destination, manifest)
    # Read the written manifest and hash each unique physical file once more.
    verified = {}
    for name, digest in read(destination)["files"].items():
        from pathlib import Path
        path = Path(name)
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if identity not in verified:
            verified[identity] = sha(path)
        assert verified[identity] == digest, name
    print(f"SEALED_AND_VERIFIED {len(files)} files; 6 native accounts/benches; family rejected")


if __name__ == "__main__":
    main()
