"""Reconcile actual native-loaded columns,not merely prepared CSV aliases."""

from pathlib import Path
import pandas as pd
import yaml

from common import HERE, read, save, sha


def main():
    out = HERE / "runtime/accounts_v1"
    attempts = read(out / "accounts.json") + read(HERE/"runtime/accounts_remaining_v1/accounts.json")
    rows = [r for r in attempts if r["status"] == "ok"]
    assert len(attempts)==8 and len(rows)==4
    prepared = read(HERE / "runtime/inputs_recent/prepared.json")["markets"]["US"]
    fields = ["score_monthly_forest_stock", "score_monthly_forest_macro", "score_monthly_forest_blend"]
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
        assert "score_monthly_" in text and "decision_monthly" in text
        assert "revenue_blend" not in text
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
            inherited_old_blend_fields_not_selected=True,
            passed=True,
        ),
    )
    print("NATIVE_FIELD_AUDIT_PASSED", cells, "cells", len(rows), "accounts", flush=True)


if __name__ == "__main__":
    main()
