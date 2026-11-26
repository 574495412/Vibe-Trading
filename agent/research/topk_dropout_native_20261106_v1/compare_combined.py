"""Audit the combined candidate against three verified native control strategies."""

import argparse
import ast
from pathlib import Path

import pandas as pd

from compare_aggressive import monthly_diagnostics
from evaluate_factor_round import diagnose
from filing_response import compute_filing_scores
from run_native import HERE, PRIOR, read, save, sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors


def verify_components(out, *, intermediate_round=False):
    filing = HERE / "runtime/factor_round_7_lineage"
    acceleration = HERE / "runtime/aggressive_round_v1"
    assert sha(out / "filing_event_manifest.json") == sha(filing / "filing_event_manifest.json")
    mode = "intermediate_acceleration_filing" if intermediate_round else "acceleration_filing"
    meta = read(out / "candidate_inputs.json")[mode]
    inputs = meta["extra_input_hashes"]
    (spy_path,) = (Path(p) for p in inputs if p.endswith("/inputs/SPY.US.csv"))
    close = pd.read_csv(PRIOR / "inputs/US/total_return.csv", index_col=0, parse_dates=True)
    reference = pd.read_csv(PRIOR / "inputs/US/factors/MOM.csv", index_col=0, parse_dates=True)
    spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
    _, event, filing_score = compute_filing_scores(
        Registry(), close, spy, reference, read(out / "filing_event_manifest.json")
    )
    old_filing = pd.read_csv(
        filing / "candidates/filing_overlay/scores.csv", index_col=0, parse_dates=True, float_precision="round_trip"
    )
    pd.testing.assert_frame_equal(filing_score, old_filing)
    old_acceleration = pd.read_csv(
        acceleration / "candidates/acceleration_overlay/scores.csv", index_col=0, parse_dates=True,
        float_precision="round_trip",
    )
    expected = combine_factors(
        {"price": old_acceleration, "filing": event.rank(axis=1, pct=True)},
        method="equal", standardize=False,
    ).composite
    if intermediate_round:
        current = HERE / "runtime/acceleration_filing_v1"
        stored = pd.read_csv(
            current / "candidates/acceleration_filing/scores.csv", index_col=0, parse_dates=True,
            float_precision="round_trip",
        )
        pd.testing.assert_frame_equal(expected, stored)
        intermediate = (
            Registry().compute("core_intermediate_momentum_12_7", {"close": close})
            .reindex_like(reference).where(reference.notna())
        )
        expected = (2 * stored.rank(axis=1, pct=True) + intermediate.rank(axis=1, pct=True)) / 3
        screened = pd.read_csv(
            HERE / "runtime/intermediate_screen_v1/scores/blend_core_intermediate_momentum_12_7.csv",
            index_col=0, parse_dates=True, float_precision="round_trip",
        )
        pd.testing.assert_frame_equal(expected, screened, check_exact=True)
    actual = pd.read_csv(Path(meta["score_file"]), index_col=0, parse_dates=True, float_precision="round_trip")
    pd.testing.assert_frame_equal(expected, actual, check_exact=intermediate_round)
    return {
        "filing_manifest_identical": True,
        "filing_control_reproduced": True,
        "combined_scores_reproduced_from_archived_acceleration": True,
        "screened_intermediate_scores_verified": intermediate_round,
        "mean_cross_sectional_pearson_vs_filing": float(actual.corrwith(old_filing, axis=1).mean()),
        "mean_cross_sectional_pearson_vs_acceleration": float(actual.corrwith(old_acceleration, axis=1).mean()),
    }


def annual_returns(run):
    equity = pd.read_csv(run / "artifacts/equity.csv", index_col="timestamp", parse_dates=True).equity
    year_ends = equity.groupby(equity.index.year).last()
    initial = read(run / "config.json")["initial_cash"]
    return {str(y): float(v) for y, v in year_ends.div(year_ends.shift(1, fill_value=initial)).sub(1).items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--intermediate-round", action="store_true")
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    new = read(out / "results.json")
    filing = HERE / "runtime/factor_round_7_lineage"
    acceleration = HERE / "runtime/aggressive_round_v1"
    controls = read(filing / "results.json")["accounts"]
    controls += [
        row for row in read(acceleration / "results.json")["accounts"] if row["mode"] == "acceleration_overlay"
    ]
    by_key = {(row["mode"], row["cost"], row["claim"]): row for row in controls}
    mode = "intermediate_acceleration_filing" if args.intermediate_round else "acceleration_filing"
    candidate_factor = read(out / "candidate_inputs.json")[mode]["factor_result"]
    factors = {
        "drop1": read(filing / "factor_result.json"),
        "filing_overlay": read(filing / "candidate_inputs.json")["filing_overlay"]["factor_result"],
        "acceleration_overlay": read(acceleration / "candidate_inputs.json")["acceleration_overlay"]["factor_result"],
    }
    if args.intermediate_round:
        current = HERE / "runtime/acceleration_filing_v1"
        current_rows = read(current / "results.json")["accounts"]
        controls += current_rows
        by_key.update({(row["mode"], row["cost"], row["claim"]): row for row in current_rows})
        factors["acceleration_filing"] = read(current / "candidate_inputs.json")["acceleration_filing"]["factor_result"]
    scenarios = []
    for candidate in new["accounts"]:
        run = Path(candidate["run_dir"])
        ast.parse((run / "code/signal_engine.py").read_text())
        comparisons = {}
        for mode in factors:
            reference = by_key[mode, candidate["cost"], candidate["claim"]]
            ref = Path(reference["run_dir"])
            assert reference["complete"]
            assert read(run / "config.json") == {**read(ref / "config.json"), "artifact_id": candidate["artifact_id"]}
            trial_prov, ref_prov = (read(p / "research_provenance.json") for p in (run, ref))
            for key in ("source_sha256", "signal_sha256"):
                assert trial_prov[key] == ref_prov[key], key
            item = {"complete": candidate["complete"]}
            if candidate["complete"]:
                delta = candidate["calendar_cagr"] - reference["calendar_cagr"]
                dd_improvement = candidate["max_drawdown"] - reference["max_drawdown"]
                item.update(
                    cagr_delta=delta, drawdown_improvement=dd_improvement,
                    both_improve=delta > 0 and dd_improvement > 0,
                )
            comparisons[mode] = item
        row = {
            "cost": candidate["cost"], "claim": candidate["claim"], "complete": candidate["complete"],
            "comparisons": comparisons,
        }
        if candidate["complete"]:
            row.update(
                calendar_cagr=candidate["calendar_cagr"], max_drawdown=candidate["max_drawdown"],
                final_value=candidate["final_value"], fees=candidate["fees"],
                elective_replacements=candidate["elective_replacements"],
                **monthly_diagnostics(run), annual_returns=annual_returns(run),
            )
        scenarios.append(row)
    assert len(scenarios) == 4
    save(out / "combined_comparison.json", {
        "component_verification": verify_components(out, intermediate_round=args.intermediate_round),
        "independent_out_of_sample": False,
        "prediction": {mode: diagnose(factor, candidate_factor) for mode, factor in factors.items()},
        "all_scenarios_improve_both_enhanced_controls": all(
            row["comparisons"][mode].get("both_improve", False)
            for row in scenarios for mode in ("filing_overlay", "acceleration_overlay")
        ),
        "all_scenarios_improve_incumbent": all(
            row["comparisons"].get("acceleration_filing", {}).get("both_improve", False) for row in scenarios
        ) if args.intermediate_round else None,
        "prior_aggressive_gate": all(
            row["complete"] and row["comparisons"]["filing_overlay"]["cagr_delta"] >= 0.05
            and row["max_drawdown"] >= -0.40 for row in scenarios
        ),
        "scenarios": scenarios,
        "controls": [
            {**{key: row[key] for key in ("mode", "cost", "claim", "calendar_cagr", "max_drawdown")},
             **monthly_diagnostics(Path(row["run_dir"])), "annual_returns": annual_returns(Path(row["run_dir"]))}
            for row in controls
        ],
    })


if __name__ == "__main__":
    main()
