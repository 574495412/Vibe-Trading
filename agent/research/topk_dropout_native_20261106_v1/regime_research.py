"""Causal market states and selectors trained on completed native account windows."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from filing_response import compute_filing_scores
from run_native import HERE, PRIOR, read, read_factor_result, save, sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool

BASELINE = "acceleration_filing"
POOL = {
    BASELINE: "acceleration_filing_v1",
    "filing_overlay": "factor_round_7_lineage",
    "acceleration_overlay": "aggressive_round_v1",
    "intermediate_acceleration_filing": "intermediate_combined_v1",
    "riskadj": "regime_components_v1",
    "intermediate": "regime_components_v1",
}
FIXED = {"trend": BASELINE, "range": "intermediate_acceleration_filing", "risk": "riskadj"}


def market_states(spy, dates):
    features = pd.DataFrame({
        "spy_close": spy,
        "ma200": spy.rolling(200, min_periods=200).mean(),
        "return21": spy.div(spy.shift(21)).sub(1),
        "volatility21": spy.pct_change(fill_method=None).rolling(21, min_periods=21).std() * np.sqrt(252),
    }).reindex(dates)
    if features.isna().any().any() or not np.isfinite(features).all().all():
        raise ValueError("market state requires complete observed SPY history")
    risky = features.spy_close.lt(features.ma200) | features.volatility21.gt(0.20)
    features["state"] = np.where(risky, "risk", np.where(features.return21.gt(0), "trend", "range"))
    return features


def component_scores(close, reference, spy, manifest):
    registry = Registry()
    m12, event, filing = compute_filing_scores(registry, close, spy, reference, manifest)
    mask = reference.notna()
    acceleration = registry.compute("core_momentum_acceleration_231_21", {"close": close}).reindex_like(reference).where(mask)
    intermediate = registry.compute("core_intermediate_momentum_12_7", {"close": close}).reindex_like(reference).where(mask)
    price = (2 * m12.rank(axis=1, pct=True) + acceleration.rank(axis=1, pct=True)) / 3
    current = combine_factors(
        {"price": price, "filing": event.rank(axis=1, pct=True)}, method="equal", standardize=False
    ).composite
    riskadj = registry.compute("core_risk_adjusted_momentum_252_21", {"close": close}).reindex_like(reference).where(mask)
    return {
        BASELINE: current, "filing_overlay": filing, "acceleration_overlay": price,
        "intermediate_acceleration_filing": (2 * current.rank(axis=1, pct=True) + intermediate.rank(axis=1, pct=True)) / 3,
        "riskadj": riskadj, "intermediate": intermediate,
    }


def choose_plan(states, history):
    rows = []
    for date, current in states.iterrows():
        past = history.loc[history.index <= date].tail(24)
        chosen, reason = BASELINE, "bootstrap"
        same = past.loc[past.state.eq(current.state)]
        values = {}
        if len(past) >= 12:
            global_score = past[list(POOL)].mean() - 0.5 * past[list(POOL)].std()
            score = global_score
            reason = "global_fallback"
            if len(same) >= 4:
                state_score = same[list(POOL)].mean() - 0.5 * same[list(POOL)].std()
                weight = len(same) / (len(same) + 12)
                score = weight * state_score + (1 - weight) * global_score
                reason = "state_shrinkage"
            values = {name: float(value) for name, value in score.items()}
            winner = min(values, key=lambda name: (-values[name], name))
            if values[winner] - values[BASELINE] >= 0.0025:
                chosen = winner
            else:
                reason += "_no_margin"
        rows.append({
            "date": str(date.date()), "state": current.state, "fixed": FIXED[current.state],
            "learned": chosen, "history_months": len(past), "same_state_months": len(same),
            "history_last_end": str(past.index[-1].date()) if len(past) else None,
            "reason": reason, "scores": values,
        })
    return rows


def apply_plan(scores, plan, policy):
    out = scores[BASELINE].copy()
    for row in plan:
        date = pd.Timestamp(row["date"])
        out.loc[date] = scores[row[policy]].loc[date]
    return out


def load_pool():
    accounts, inputs = {}, {}
    for mode, batch in POOL.items():
        folder = HERE / "runtime" / batch
        result = folder / "results.json"
        meta_file = folder / "candidate_inputs.json"
        inputs.update({str(p): sha(p) for p in (result, meta_file)})
        selected = [row for row in read(result)["accounts"] if row["mode"] == mode]
        assert len(selected) == 4 and all(row["complete"] and row["bench"]["status"] == "recorded" for row in selected)
        for row in selected:
            run = Path(row["run_dir"])
            for name in ("config.json", "research_provenance.json", "artifacts/equity.csv", "bench_readback.json"):
                path = run / name
                inputs[str(path)] = sha(path)
        accounts[mode] = selected
        meta = read(meta_file)[mode]
        score_file = Path(meta["score_file"])
        assert sha(score_file) == meta["score_sha256"]
        inputs[str(score_file)] = meta["score_sha256"]
    reference = Path(accounts[BASELINE][0]["run_dir"])
    for rows in accounts.values():
        for row in rows:
            original = next(x for x in accounts[BASELINE] if (x["cost"], x["claim"]) == (row["cost"], row["claim"]))
            left, right = Path(row["run_dir"]), Path(original["run_dir"])
            assert read(left / "config.json") == {**read(right / "config.json"), "artifact_id": row["artifact_id"]}
            for key in ("source_sha256", "signal_sha256"):
                assert read(left / "research_provenance.json")[key] == read(reference / "research_provenance.json")[key]
    return accounts, inputs


def native_history(accounts, states):
    returns = {}
    for name, rows in accounts.items():
        (account,) = (row for row in rows if row["cost"] == "stress" and row["claim"] == "gross")
        run = Path(account["run_dir"])
        equity = pd.read_csv(
            run / "artifacts/equity.csv", index_col="timestamp", parse_dates=True, float_precision="round_trip"
        ).equity
        sampled = equity.reindex(states.index)
        assert states.index[0] < equity.index[0]
        sampled.iloc[0] = read(run / "config.json")["initial_cash"]
        assert sampled.notna().all() and sampled.gt(0).all()
        returns[name] = np.log(sampled / sampled.shift(1)).iloc[1:]
    history = pd.DataFrame(returns)
    history["state"] = states.state.shift(1).iloc[1:]
    return history


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="regime_design_v1")
    out = HERE / "runtime" / parser.parse_args().batch
    out.mkdir(parents=True, exist_ok=False)
    accounts, inputs = load_pool()
    base = HERE / "runtime/acceleration_filing_v1"
    meta = read(base / "candidate_inputs.json")[BASELINE]
    inputs.update(meta["extra_input_hashes"])
    (spy_path,) = (Path(p) for p in inputs if p.endswith("/inputs/SPY.US.csv"))
    close_path, reference_path = (PRIOR / "inputs/US" / p for p in ("total_return.csv", "factors/MOM.csv"))
    labels = PRIOR / "inputs/US/factors/returns.csv"
    inputs.update({str(p): sha(p) for p in (close_path, reference_path, labels, Path(__file__), HERE / "protocol_regime.md")})
    for path, digest in inputs.items():
        assert sha(Path(path)) == digest, path
    close = pd.read_csv(close_path, index_col=0, parse_dates=True)
    reference = pd.read_csv(reference_path, index_col=0, parse_dates=True)
    spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
    manifest = read(base / "filing_event_manifest.json")
    states = market_states(spy, reference.index)
    scores = component_scores(close, reference, spy, manifest)
    for name, batch in POOL.items():
        archived = pd.read_csv(
            HERE / "runtime" / batch / "candidates" / name / "scores.csv",
            index_col=0, parse_dates=True, float_precision="round_trip",
        )
        pd.testing.assert_frame_equal(scores[name], archived, check_exact=True)
    history = native_history(accounts, states)
    plan = choose_plan(states, history)
    cutoff = pd.Timestamp("2025-01-01")
    future_spy = spy.copy()
    future_spy.loc[cutoff:] *= 2
    future_history = history.copy()
    future_history.loc[cutoff:, list(POOL)] += np.arange(len(POOL)) + 0.5
    changed_plan = choose_plan(market_states(future_spy, reference.index), future_history)
    assert ([row for row in plan if pd.Timestamp(row["date"]) < cutoff]
            == [row for row in changed_plan if pd.Timestamp(row["date"]) < cutoff])
    changed_close = close.copy()
    changed_close.loc[cutoff:] *= np.linspace(1.1, 2, len(close.loc[cutoff:]))[:, None]
    changed_scores = component_scores(changed_close, reference, future_spy, manifest)
    strategies = {f"regime_{p}": apply_plan(scores, plan, p) for p in ("fixed", "learned")}
    for policy in ("fixed", "learned"):
        pd.testing.assert_frame_equal(
            strategies[f"regime_{policy}"].loc[:"2024-12-31"],
            apply_plan(changed_scores, changed_plan, policy).loc[:"2024-12-31"], check_exact=True,
        )
    states.to_csv(out / "market_states.csv")
    history.to_csv(out / "native_training_windows.csv")
    save(out / "selection_plan.json", plan)
    analyses = {}
    all_scores = {**scores, **strategies}
    for name, frame in all_scores.items():
        file = out / f"{name}.csv"
        frame.to_csv(file)
        analyses[name] = {}
        for state in ("all", "trend", "range", "risk"):
            chosen = frame if state == "all" else frame.loc[states.state.eq(state)]
            if chosen.empty:
                analyses[name][state] = {"observations": 0, "status": "no_state_observations"}
                continue
            folder = out / "factor" / name / state
            folder.mkdir(parents=True)
            subset = folder / "scores.csv"
            chosen.to_csv(subset)
            result = read_factor_result(FactorAnalysisTool(), subset, labels, folder / "analysis")
            analyses[name][state] = {"observations": len(chosen), "small_sample": len(chosen) < 6, "result": result}
    save(out / "design.json", {
        "protocol_sha256": sha(HERE / "protocol_regime.md"), "input_hashes": inputs,
        "score_hashes": {str(out / f"{name}.csv"): sha(out / f"{name}.csv") for name in all_scores},
        "plan_sha256": sha(out / "selection_plan.json"), "states_sha256": sha(out / "market_states.csv"),
        "future_prefix_verified": True, "components_exactly_reproduced": True,
        "state_counts": states.state.value_counts().to_dict(), "factor_analysis": analyses,
        "independent_out_of_sample": False,
    })
    print("STATE_COUNTS", states.state.value_counts().to_dict(), flush=True)
    print("LEARNED_CHOICES", pd.Series([r["learned"] for r in plan]).value_counts().to_dict(), flush=True)


if __name__ == "__main__":
    main()
