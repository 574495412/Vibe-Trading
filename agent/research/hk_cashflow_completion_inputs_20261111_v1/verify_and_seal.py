"""Verify new cells, unchanged observed values and real native factor receipts."""
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def main():
    old = HERE.parent / "hk_cashflow_inputs_native_20261111_v1"
    stage = HERE / "runtime/factors_v1"
    source = old / "runtime/factors_v1"
    differences = {}
    for factor in ("baseline", "raw_ocfy", "ocfy_blend"):
        a, b = (pd.read_csv(p / f"{factor}.csv", index_col=0, float_precision="round_trip")
                for p in (source, stage))
        assert a.index.equals(b.index) and a.columns.equals(b.columns)
        assert not (a.notna() & b.isna()).any().any()
        changed = ~np.isclose(a, b, equal_nan=True, rtol=0, atol=1e-14)
        cells = [dict(decision=str(a.index[i]), symbol=a.columns[j],
                      previous=None if pd.isna(a.iat[i, j]) else a.iat[i, j],
                      completed=b.iat[i, j]) for i, j in zip(*np.where(changed), strict=True)]
        differences[factor] = cells
        if factor == "raw_ocfy":
            assert all(row["previous"] is None for row in cells)
            assert all(row["symbol"] in ("0002.HK", "0003.HK") for row in cells)
        assert not changed[a.index >= "2022-01-01"].any()
    receipts = read(stage / "factor_receipts.json")
    assert len(receipts) == 18
    files = set(HERE.glob("*.py")) | set(HERE.glob("*.json")) | set(HERE.glob("*.log")) | set(HERE.glob("*.md"))
    files.discard(HERE / "completion.json")
    files.update(stage.glob("*.json"))
    files.update(stage.glob("*.csv"))
    for row in receipts:
        result = row["result"]
        folder = Path(result["output_dir"])
        assert result["status"] == "ok"
        assert sha(folder / "group_equity.csv") == row["group_sha256"]
        ic = pd.read_csv(folder / "ic_series.csv").IC
        assert len(ic) == result["ic_count"] and abs(ic.mean() - result["ic_mean"]) < 5.1e-7
        files.update(folder / name for name in ("ic_series.csv", "ic_summary.json", "group_equity.csv"))
    save(HERE / "input_change_audit.json", dict(changed_cells=differences,
        observed_raw_values_unchanged=True, all_scores_from_2022_unchanged=True,
        rank_changes_from_common_pool_expansion=True,
        original_result_sha256=sha(old / "completion.json")))
    files.add(HERE / "input_change_audit.json")
    digests = {str(f.relative_to(HERE)): sha(f) for f in sorted(files)}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        admitted_issuer_years=70, native_factor_analysis_calls=18,
        raw_input_cells_added=len(differences["raw_ocfy"]),
        independent_oos=False, sha256=digests))
    assert all(sha(HERE / name) == digest for name, digest in digests.items())
    print("SEALED_COMPLETED_INPUTS", len(digests), "new_cells", len(differences["raw_ocfy"]), flush=True)


if __name__ == "__main__":
    main()
