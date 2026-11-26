"""Cache registered features and batch native factor diagnostics across horizons."""

import argparse
import importlib.util
import time
from pathlib import Path

import numpy as np
import pandas as pd

from evaluate_factor_round import diagnose
from filing_response import compute_filing_scores
from run_native import HERE, PRIOR, ROOT, read, read_factor_result, save, sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool

FACTOR_IDS = (
    "core_equity_reversal_5",
    "core_equity_momentum_63_5",
    "academic_strev",
    "core_recent_momentum_126_21",
    "core_intermediate_momentum_12_7",
    "core_momentum_252_21",
    "core_momentum_acceleration_231_21",
    "core_risk_adjusted_momentum_252_21",
)
OVERLAYS = ("core_equity_reversal_5", "core_equity_momentum_63_5", "academic_strev")
HORIZONS = (5, 10, 21)


def compute_scores(close, reference, manifest, spy, overlays=OVERLAYS):
    registry = Registry()
    scores = {}
    for factor_id in FACTOR_IDS:
        panel = {"close": close}
        if factor_id == "core_momentum_252_21":
            panel.update(cash_dividend=close * 0, split_ratio=close * 0 + 1)
        scores[factor_id] = registry.compute(factor_id, panel).reindex_like(reference).where(reference.notna())
        assert scores[factor_id].notna().equals(reference.notna()), factor_id
    m12, event, _ = compute_filing_scores(registry, close, spy, reference, manifest)
    acceleration = scores["core_momentum_acceleration_231_21"]
    price = (2 * m12.rank(axis=1, pct=True) + acceleration.rank(axis=1, pct=True)) / 3
    scores["filing"] = event
    scores["incumbent"] = combine_factors(
        {"price": price, "filing": event.rank(axis=1, pct=True)}, method="equal", standardize=False
    ).composite
    for name in overlays:
        scores[f"blend_{name}"] = (2 * scores["incumbent"].rank(axis=1, pct=True)
                                  + scores[name].rank(axis=1, pct=True)) / 3
    return scores


def forward_labels(close, reference, events, horizon):
    labels = close.shift(-horizon).div(close).sub(1).reindex_like(reference).where(reference.notna())
    positions = close.index.get_indexer(reference.index)
    assert (positions >= 0).all() and (positions + horizon < len(close)).all()
    for event in events:
        if event["kind"] in {"dividend", "split"} or event["symbol"] not in labels:
            continue
        day = pd.Timestamp(event["date"])
        for date, offset in zip(reference.index, positions, strict=True):
            if date < day <= close.index[offset + horizon]:
                labels.at[date, event["symbol"]] = np.nan
    return labels


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--intermediate-round", action="store_true")
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    protocol = HERE / ("protocol_intermediate_combined.md" if args.intermediate_round else "protocol_multihorizon.md")
    overlays = ("core_intermediate_momentum_12_7",) if args.intermediate_round else OVERLAYS
    save(out / "protocol.json", {"text": protocol.read_text(), "sha256": sha(protocol)})
    inputs = PRIOR / "inputs/US"
    prepared = read(PRIOR / "prepared.json")
    close_path = inputs / "total_return.csv"
    reference_path = inputs / "factors/MOM.csv"
    for path in (close_path, reference_path):
        assert sha(path) == prepared["input_hashes"][str(path)]
    close = pd.read_csv(close_path, index_col=0, parse_dates=True)
    reference = pd.read_csv(reference_path, index_col=0, parse_dates=True)
    control = HERE / "runtime/acceleration_filing_v1"
    meta = read(control / "candidate_inputs.json")["acceleration_filing"]
    for path, digest in meta["extra_input_hashes"].items():
        assert sha(Path(path)) == digest
    (spy_path,) = (Path(p) for p in meta["extra_input_hashes"] if p.endswith("/inputs/SPY.US.csv"))
    spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
    manifest_path = control / "filing_event_manifest.json"
    manifest = read(manifest_path)
    scores = compute_scores(close, reference, manifest, spy, overlays)
    archived = pd.read_csv(Path(meta["score_file"]), index_col=0, parse_dates=True)
    pd.testing.assert_frame_equal(scores["incumbent"], archived)
    cutoff = pd.Timestamp("2025-01-01")
    changed = close.copy()
    changed.loc[cutoff:] *= np.linspace(1.1, 2.1, len(changed.loc[cutoff:]))[:, None]
    perturbed = compute_scores(changed, reference, manifest, spy, overlays)
    for name, frame in scores.items():
        pd.testing.assert_frame_equal(frame.loc[:"2024-12-31"], perturbed[name].loc[:"2024-12-31"])
        folder = out / "scores"
        folder.mkdir(exist_ok=True)
        frame.to_csv(folder / f"{name}.csv")
    rows = read(control / "accounts.json")
    cfg_path = Path(rows[0]["run_dir"]) / "config.json"
    events = read(cfg_path)["us_corporate_actions"]
    receipts = {}
    cache = {}
    score_hashes = {str(p): sha(p) for p in (out / "scores").glob("*.csv")}

    def analyze(name, horizon, labels, mask_name):
        key = f"{horizon}/{mask_name}/{name}"
        if key in cache:
            return cache[key]
        folder = out / "analysis" / str(horizon) / mask_name
        folder.mkdir(parents=True, exist_ok=True)
        score_path = folder / f"{name}.csv"
        label_path = folder / "returns.csv"
        scores[name].where(labels.notna()).to_csv(score_path)
        labels.to_csv(label_path)
        result = read_factor_result(FactorAnalysisTool(), score_path, label_path, folder / name)
        receipts[key] = {
            "factor_sha256": sha(score_path), "return_sha256": sha(label_path), "result": result,
        }
        save(out / "tool_receipts.json", receipts)
        cache[key] = result
        return result

    diagnostics = {}
    for horizon in HORIZONS:
        labels = forward_labels(close, reference, events, horizon)
        for name, frame in scores.items():
            paired = labels.where(frame.notna() & scores["incumbent"].notna())
            mask_name = "filing" if name == "filing" else "common"
            candidate = analyze(name, horizon, paired, mask_name)
            diagnostics.setdefault(name, {})[str(horizon)] = {
                "result": candidate,
                "label_cells": int(paired.notna().sum().sum()),
                "vs_12_1": diagnose(analyze("core_momentum_252_21", horizon, paired, mask_name), candidate),
                "vs_incumbent": diagnose(analyze("incumbent", horizon, paired, mask_name), candidate),
                "mean_pearson_vs_incumbent": float(frame.corrwith(scores["incumbent"], axis=1).mean()),
            }
        print("DONE_HORIZON", horizon, "native_factor_calls", len(receipts), flush=True)
    queue = []
    for name in overlays:
        key = f"blend_{name}"
        row = diagnostics[key]["21"]
        if row["vs_incumbent"]["prediction_pass"] and row["mean_pearson_vs_incumbent"] < 0.99:
            queue.append({
                "mode": key, "component_id": name,
                "score_file": str(out / "scores" / f"{key}.csv"),
                "score_sha256": sha(out / "scores" / f"{key}.csv"),
                "ic_delta": row["vs_incumbent"]["candidate_mean_ic"] - row["vs_incumbent"]["control_mean_ic"],
            })
    queue.sort(key=lambda row: (-row["ic_delta"], row["mode"]))
    registry = Registry()
    source_paths = {Path(importlib.util.find_spec(registry.get(name).module_path).origin) for name in FACTOR_IDS}
    source_paths.update({
        Path(__file__), HERE / "filing_response.py", ROOT / "agent/src/quantlib/combination.py",
        ROOT / "agent/src/factors/zoo/core/filing_response_excess_return.py",
    })
    save(out / "summary.json", {
        "protocol_sha256": sha(protocol),
        "inputs": {str(p): sha(p) for p in (close_path, reference_path, spy_path, manifest_path, cfg_path)},
        "source_hashes": {str(p): sha(p) for p in source_paths},
        "score_hashes": score_hashes, "causality_prefix_verified": True,
        "independent_out_of_sample": False, "observation_dates": len(reference),
        "unique_scores": len(scores), "native_factor_calls": len(receipts),
        "elapsed_seconds": time.monotonic() - started,
        "diagnostics": diagnostics, "native_account_queue": queue[:2],
    })
    print("ACCOUNT_QUEUE", queue[:2], flush=True)


if __name__ == "__main__":
    main()
