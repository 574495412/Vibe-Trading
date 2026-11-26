"""Audit native regime accounts and select a method using the development prefix."""

import argparse
import ast
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from compare_aggressive import monthly_diagnostics
from regime_research import BASELINE, POOL, load_pool
from run_native import HERE, read, save, sha


def period_metrics(equity, initial_cash, start, end):
    subset = equity.loc[start:end]
    before = equity.loc[equity.index < pd.Timestamp(start)]
    seed = float(before.iloc[-1]) if len(before) else initial_cash
    values = np.r_[seed, subset.to_numpy()]
    years = (subset.index[-1] - subset.index[0]).days / 365.25
    total = float(values[-1] / seed - 1)
    return {
        "total_return": total, "calendar_cagr": float((1 + total) ** (1 / years) - 1),
        "max_drawdown": float((values / np.maximum.accumulate(values) - 1).min()),
    }


def account_periods(row):
    run = Path(row["run_dir"])
    equity = pd.read_csv(
        run / "artifacts/equity.csv", index_col="timestamp", parse_dates=True, float_precision="round_trip"
    ).equity
    initial = read(run / "config.json")["initial_cash"]
    periods = {
        "development": period_metrics(equity, initial, "2023-04-03", "2024-12-31"),
        "evaluation": period_metrics(equity, initial, "2025-01-01", "2026-09-30"),
    }
    changed = equity.copy()
    changed.loc["2025-01-01":] *= 10
    assert periods["development"] == period_metrics(changed, initial, "2023-04-03", "2024-12-31")
    return periods


def verify_benches(accounts):
    checked = 0
    for rows in accounts.values():
        for row in rows:
            run = Path(row["run_dir"])
            database = run.parents[1] / "strategy_store.db"
            with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
                (bench,) = db.execute(
                    "select run_dir, annual_return, max_drawdown from bench_history where artifact_id = ?",
                    (row["artifact_id"],),
                ).fetchall()
            assert bench[0] == str(run)
            np.testing.assert_allclose(bench[1:], [row["native_annual_return"], row["max_drawdown"]], atol=2e-6)
            checked += 1
    return checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="regime_switch_v1")
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    design = HERE / "runtime/regime_design_v1"
    study = read(design / "design.json")
    for path, digest in (study["input_hashes"] | study["score_hashes"]).items():
        assert sha(Path(path)) == digest, path
    assert sha(design / "selection_plan.json") == study["plan_sha256"]
    accounts, _ = load_pool()
    checked_benches = verify_benches(accounts)
    native = read(out / "results.json")
    policies = {name: [row for row in native["accounts"] if row["mode"] == name]
                for name in ("regime_fixed", "regime_learned")}
    assert all(len(rows) == 4 for rows in policies.values())
    checked_benches += verify_benches(policies)
    baselines = {(row["cost"], row["claim"]): row for row in accounts[BASELINE]}
    comparisons = {}
    for name, rows in policies.items():
        planned = pd.read_csv(design / f"{name}.csv", index_col=0, parse_dates=True, float_precision="round_trip")
        actual = pd.read_csv(
            out / "candidates" / name / "scores.csv", index_col=0, parse_dates=True, float_precision="round_trip"
        )
        pd.testing.assert_frame_equal(planned, actual, check_exact=True)
        scenarios = []
        for row in rows:
            assert row["complete"]
            reference = baselines[row["cost"], row["claim"]]
            run, prior = Path(row["run_dir"]), Path(reference["run_dir"])
            ast.parse((run / "code/signal_engine.py").read_text())
            assert read(run / "config.json") == {**read(prior / "config.json"), "artifact_id": row["artifact_id"]}
            for key in ("source_sha256", "signal_sha256"):
                assert read(run / "research_provenance.json")[key] == read(prior / "research_provenance.json")[key]
            cagr_delta = row["calendar_cagr"] - reference["calendar_cagr"]
            dd_improvement = row["max_drawdown"] - reference["max_drawdown"]
            scenarios.append({
                **{key: row[key] for key in ("cost", "claim", "calendar_cagr", "max_drawdown",
                                             "final_value", "fees", "elective_replacements", "fill_count")},
                "cagr_delta": cagr_delta, "drawdown_improvement": dd_improvement,
                "both_improve": cagr_delta > 0 and dd_improvement > 0,
                "periods": account_periods(row), **monthly_diagnostics(run),
            })
        comparisons[name] = {
            "all_scenarios_both_improve": all(row["both_improve"] for row in scenarios),
            "scenarios": scenarios,
        }
    method_rows = {**policies, BASELINE: accounts[BASELINE]}
    ranking = []
    for name, rows in method_rows.items():
        (row,) = (r for r in rows if r["cost"] == "stress" and r["claim"] == "gross")
        development = account_periods(row)["development"]
        ranking.append({"method": name, **development, "eligible": development["max_drawdown"] >= -0.35})
    ranking.sort(key=lambda r: (-r["calendar_cagr"], r["method"] != BASELINE, r["method"]))
    eligible = [row for row in ranking if row["eligible"]]
    selected = eligible[0]["method"] if eligible else None
    history = pd.read_csv(design / "native_training_windows.csv", index_col=0)
    conditional = {}
    for state, frame in history.groupby("state"):
        scores = frame[list(POOL)].mean() - 0.5 * frame[list(POOL)].std()
        conditional[state] = {
            "completed_training_windows": len(frame), "small_sample": len(frame) < 6,
            "mean_log_net_return": frame[list(POOL)].mean().to_dict(),
            "mean_minus_half_std": scores.to_dict(),
        }
    save(out / "regime_comparison.json", {
        "state_counts": study["state_counts"], "native_bench_rows_read": checked_benches,
        "plan_and_native_scores_exact": True, "future_prefix_verified": True,
        "independent_out_of_sample": False, "development_ranking": ranking,
        "selected_method": selected, "conditional_native_shadow_statistics": conditional,
        "policy_comparisons": comparisons,
        "baseline_scenarios": [
            {**{key: row[key] for key in ("cost", "claim", "calendar_cagr", "max_drawdown", "final_value")},
             "periods": account_periods(row), **monthly_diagnostics(Path(row["run_dir"]))}
            for row in accounts[BASELINE]
        ],
    })
    print("DEVELOPMENT_SELECTION", selected, ranking, flush=True)


if __name__ == "__main__":
    main()
