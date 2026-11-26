"""Audit the frozen factor trial against the previous native one-replacement control."""

import argparse
import csv
from pathlib import Path

import pandas as pd
import yaml

from run_native import HERE, read, save, sha

PERIODS = {
    "2023-2024": ("2023-03-01", "2024-12-31"),
    "2025": ("2025-01-01", "2025-12-31"),
    "2026": ("2026-01-01", "2026-09-30"),
}


def load_bridge(path):
    return {entry["symbol"]: entry for entry in yaml.safe_load(path.read_text())["sources"]}


def verify_only_scores_change(reference, comparison):
    original = load_bridge(reference)
    modified = load_bridge(comparison)
    assert original.keys() == modified.keys()
    rows = 0
    for symbol, entry in original.items():
        candidate = modified[symbol]
        assert entry == {**candidate, "path": entry["path"]}
        if entry["path"] == candidate["path"]:
            continue
        with open(entry["path"], newline="") as left, open(candidate["path"], newline="") as right:
            control_csv, trial_csv = csv.reader(left), csv.reader(right)
            header = next(control_csv)
            assert header == next(trial_csv)
            score_col = header.index("score_MOM")
            for a, b in zip(control_csv, trial_csv, strict=True):
                assert a[:score_col] + a[score_col + 1 :] == b[:score_col] + b[score_col + 1 :], symbol
                rows += 1
    return rows


def diagnose(control, candidate):
    def ic_series(result):
        return pd.read_csv(Path(result["output_dir"]) / "ic_series.csv", index_col=0, parse_dates=True)["IC"]

    base, trial = ic_series(control), ic_series(candidate)
    assert base.index.equals(trial.index)
    parts = {}
    for name, (start, end) in PERIODS.items():
        baseline = float(base.loc[start:end].mean())
        outcome = float(trial.loc[start:end].mean())
        parts[name] = {"control_mean_ic": baseline, "candidate_mean_ic": outcome, "delta": outcome - baseline}
    return {
        "candidate_mean_ic": candidate["ic_mean"],
        "control_mean_ic": control["ic_mean"],
        "candidate_ir": candidate["ir"],
        "control_ir": control["ir"],
        "candidate_group_final_equity": candidate["group_final_equity"],
        "control_group_final_equity": control["group_final_equity"],
        "periods": parts,
        "prediction_pass": (
            candidate["ic_mean"] > control["ic_mean"]
            and candidate["ir"] > control["ir"]
            and sum(part["delta"] > 0 for part in parts.values()) >= 2
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--control-batch", help="Verified control batch under the same amended event contract")
    parser.add_argument("--control-mode", default="drop1", help="Baseline mode in the verified control batch")
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    outcomes = read(out / "results.json")
    prepared = read(out / "prepared.json")
    candidates = read(out / "candidate_inputs.json")
    control_rows = (
        outcomes["accounts"]
        if read(out / "protocol.json").get("holx_event_repair")
        else read(HERE / "results.json")["accounts"]
    )
    if args.control_batch:
        control_rows = read(HERE / "runtime" / args.control_batch / "results.json")["accounts"]
    baseline = {(row["cost"], row["claim"]): row for row in control_rows if row["mode"] == args.control_mode}
    evaluations = {}
    for mode, meta in candidates.items():
        scores = diagnose(outcomes["factor_result"], meta["factor_result"])
        candidate_rows = [row for row in outcomes["accounts"] if row["mode"] == mode]
        assert len(candidate_rows) == 4
        scenario_rows = []
        for row in candidate_rows:
            reference = baseline[row["cost"], row["claim"]]
            run, archived = Path(row["run_dir"]), Path(reference["run_dir"])
            cfg, old_cfg = read(run / "config.json"), read(archived / "config.json")
            assert cfg == {**old_cfg, "artifact_id": row["artifact_id"]}
            prov, old_prov = [read(folder / "research_provenance.json") for folder in (run, archived)]
            assert prov["source_sha256"] == old_prov["source_sha256"]
            assert prov["signal_sha256"] == old_prov["signal_sha256"]
            assert sha(run / "data_bridge.yaml") == prov["bridge_sha256"]
            comparison = {"cost": row["cost"], "claim": row["claim"], "status": "unknown", "account": row}
            if row["complete"]:
                cagr_delta = row["calendar_cagr"] - reference["calendar_cagr"]
                dd_delta = row["max_drawdown"] - reference["max_drawdown"]
                comparison.update(
                    status="complete",
                    cagr_delta=cagr_delta,
                    drawdown_improvement=dd_delta,
                    pass_account_gate=cagr_delta > 0 and dd_delta >= 0,
                )
            else:
                receipt = read(run / "backtest_tool_receipt.json")
                errors = receipt.get("stderr", "") + "\n" + receipt.get("stdout", "")
                comparison["native_failure"] = next(
                    (line for line in errors.splitlines() if line.startswith("UNRESOLVED_MATERIAL_ACTION:")),
                    row.get("failure_reason"),
                )
            scenario_rows.append(comparison)
        candidate_bridge = out / "candidates" / mode / "data_bridge.yaml"
        assert all(sha(Path(row["run_dir"]) / "data_bridge.yaml") == sha(candidate_bridge) for row in candidate_rows)
        checked_rows = verify_only_scores_change(Path(prepared["bridge_source"]), candidate_bridge)
        account_pass = all(r.get("pass_account_gate", False) for r in scenario_rows)
        evaluations[mode] = {
            "factor_id": meta["factor_id"],
            "prediction": scores,
            "account_gate_pass": account_pass,
            "paper_eligible": scores["prediction_pass"] and account_pass,
            "same_quote_and_eligibility_rows_checked": checked_rows,
            "scenarios": scenario_rows,
        }
    save(
        out / "admission.json",
        {
            "native_runs": outcomes["native_runs"],
            "bench_rows": outcomes["bench_rows"],
            "independent_out_of_sample": False,
            "candidates": evaluations,
        },
    )


if __name__ == "__main__":
    main()
