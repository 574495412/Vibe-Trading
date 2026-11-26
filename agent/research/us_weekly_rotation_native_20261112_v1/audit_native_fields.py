"""Reconcile actual native-loaded columns,not merely prepared CSV aliases."""

from pathlib import Path
import pandas as pd
import yaml

from common import HERE, read, save, sha


def main():
    out = HERE / "runtime/accounts_v1"
    rows = read(out / "accounts.json")
    assert len(rows) == 10 and all(r["status"] == "ok" for r in rows)
    prepared = read(HERE / "runtime/inputs_recent/prepared.json")["markets"]["US"]
    fields = ["score_weekly_rotation", "decision_rotation_weekly", "rotation_rsi3", "rotation_market_allowed"]
    sources = yaml.safe_load(Path(prepared["bridge"]).read_text())["sources"]
    canonical = Path(rows[0]["run_dir"]) / "artifacts"
    cells = files = 0
    hashes = {}
    for source in sources:
        name = "ohlcv_" + source["symbol"] + ".csv"
        artifact = canonical / name
        # Input default parsing is exactly the native LocalLoader contract.
        expected = pd.read_csv(source["path"], index_col=0, parse_dates=True)[fields]
        actual = pd.read_csv(artifact, index_col=0, parse_dates=True, float_precision="round_trip")[fields]
        expected = expected.reindex(actual.index)
        pd.testing.assert_frame_equal(
            actual, expected, check_names=False, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-12
        )
        assert actual.isna().equals(expected.isna())
        cells += int(actual.size)
        files += 1
        hashes[name] = sha(artifact)
        for row in rows[1:]:
            assert sha(Path(row["run_dir"]) / "artifacts" / name) == hashes[name]
    for row in rows:
        run = Path(row["run_dir"])
        text = (run / "code/signal_engine.py").read_text()
        assert "score_weekly_rotation" in text and "decision_rotation_weekly" in text
        assert "row.score_weekly_source" not in text
        provenance = read(run / "research_provenance.json")
        assert sha(run / "code/signal_engine.py") == provenance["signal_sha256"]
    save(
        HERE / "native_field_audit.json",
        dict(
            actual_native_accounts=len(rows),
            canonical_loaded_files=files,
            unique_native_loaded_cells=cells,
            canonical_bytes_equal_for_all_accounts=True,
            explicit_aliases=fields,
            missing_masks_exact=True,
            numeric_tolerance=1e-12,
            inherited_old_weekly_fields_not_selected=True,
            passed=True,
        ),
    )
    print("NATIVE_FIELD_AUDIT_PASSED", cells, "cells", len(rows), "accounts", flush=True)


if __name__ == "__main__":
    main()
