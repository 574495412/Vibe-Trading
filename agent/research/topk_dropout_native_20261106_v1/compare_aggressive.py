"""Compare verified native equity paths to the frozen aggressive research gate."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from run_native import HERE, read, save


def monthly_diagnostics(run: Path) -> dict:
    equity = pd.read_csv(run / "artifacts/equity.csv", parse_dates=["timestamp"], index_col="timestamp")["equity"]
    assert equity.index.is_monotonic_increasing and equity.index.is_unique and equity.gt(0).all()
    closes = equity.groupby(equity.index.to_period("M")).last()
    initial_cash = read(run / "config.json")["initial_cash"]
    returns = closes.div(closes.shift(1, fill_value=initial_cash)).sub(1)
    positive = np.log1p(returns[returns > 0])
    return {
        "worst_month": str(returns.idxmin()),
        "worst_month_return": float(returns.min()),
        "best_three_months_positive_log_return_share": float(positive.nlargest(3).sum() / positive.sum())
        if not positive.empty else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    control = HERE / "runtime/factor_round_7_lineage"
    old = read(control / "results.json")
    new = read(out / "results.json")
    references = {(row["mode"], row["cost"], row["claim"]): row for row in old["accounts"]}
    diagnostics = {}
    for candidate in new["accounts"]:
        cost, claim = candidate["cost"], candidate["claim"]
        run = Path(candidate["run_dir"])
        controls = [references[mode, cost, claim] for mode in ("drop1", "filing_overlay")]
        for reference in controls:
            ref = Path(reference["run_dir"])
            assert read(run / "config.json") == {**read(ref / "config.json"), "artifact_id": candidate["artifact_id"]}
            trial_prov, ref_prov = (read(p / "research_provenance.json") for p in (run, ref))
            for key in ("source_sha256", "signal_sha256"):
                assert trial_prov[key] == ref_prov[key], key
            assert reference["complete"]
        row = {"cost": cost, "claim": claim, "complete": candidate["complete"]}
        if candidate["complete"]:
            filing_delta = candidate["calendar_cagr"] - controls[1]["calendar_cagr"]
            row.update(
                calendar_cagr=candidate["calendar_cagr"],
                max_drawdown=candidate["max_drawdown"],
                cagr_delta_vs_12_1=candidate["calendar_cagr"] - controls[0]["calendar_cagr"],
                cagr_delta_vs_filing=filing_delta,
                passes_gate=filing_delta >= 0.05 and candidate["max_drawdown"] >= -0.40,
                **monthly_diagnostics(run),
            )
        diagnostics.setdefault(candidate["mode"], []).append(row)
    assert all(len(rows) == 4 for rows in diagnostics.values())
    save(
        out / "aggressive_comparison.json",
        {
            "control_batch": control.name,
            "independent_out_of_sample": False,
            "controls": {
                row["key"]: {
                    "calendar_cagr": row["calendar_cagr"],
                    "max_drawdown": row["max_drawdown"],
                    **monthly_diagnostics(Path(row["run_dir"])),
                }
                for row in references.values()
            },
            "candidates": {
                mode: {"passes_gate": all(r.get("passes_gate", False) for r in rows), "scenarios": rows}
                for mode, rows in diagnostics.items()
            },
        },
    )


if __name__ == "__main__":
    main()
