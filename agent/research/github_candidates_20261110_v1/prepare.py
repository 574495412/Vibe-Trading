"""Input preparation and native Registry/factor_analysis; no account calculator."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "agent"))
from src.factors.registry import Registry
from src.factors.horizon_research import decision_calendar, forward_labels
from src.tools.factor_analysis_tool import FactorAnalysisTool


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_old():
    path = HERE.parent / "horizon_regime_rd_20261107_v1/prepare.py"
    spec = importlib.util.spec_from_file_location("frozen_horizon_inputs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def factors(close, volume, eligible, market, registry):
    panel = {"close": close, "volume": volume,
             "cash_dividend": close * 0, "split_ratio": close * 0 + 1}
    names = ["qlib158_ma20", "qlib158_std20", "core_momentum_252_21"]
    if market == "HK":
        names += ["qlib158_vma20"]
    signs = read(HERE / "protocol.json")["directions"]
    scores = {name: registry.compute(name, panel) * signs[name] for name in names}
    common = eligible.copy()
    for frame in scores.values():
        common &= frame.notna()
    if market == "HK":
        common &= volume.gt(0).rolling(20, min_periods=20).sum().eq(20)
    scores = {name: frame.where(common) for name, frame in scores.items()}
    rank = {name: frame.rank(axis=1, pct=True, method="average") for name, frame in scores.items()}
    scores["price2"] = (rank["qlib158_ma20"] + rank["qlib158_std20"]) / 2
    scores["momentum"] = rank["core_momentum_252_21"]
    if market == "HK":
        scores["full3"] = (rank["qlib158_ma20"] + rank["qlib158_std20"] + rank["qlib158_vma20"]) / 3
    return scores


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / "protocol.json")
    save(out / "protocol.json", protocol)
    registry, loader = Registry(), load_old()
    source_paths = [Path(__file__), HERE / "protocol.json", HERE.parent / "horizon_regime_rd_20261107_v1/prepare.py",
                    ROOT / "agent/src/factors/horizon_research.py", ROOT / "agent/src/factors/registry.py",
                    ROOT / "agent/src/factors/base.py", ROOT / "agent/src/tools/factor_analysis_tool.py",
                    ROOT / "agent/src/factors/factor_analysis_core.py"]
    source_paths += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol["factor_ids"]]
    hashes = {str(p): sha(p) for p in source_paths}
    prepared, quality, receipts, formula_checks = {}, {}, [], []
    max_ic_error = 0.0
    for market, rules in protocol["markets"].items():
        close, eligible, _, config, raw, input_hashes = loader.load_inputs(market)
        hashes.update(input_hashes)
        volume = pd.DataFrame({s: raw[s].volume.reindex(close.index) for s in close.columns})
        assert close.index.is_unique and close.index.is_monotonic_increasing and close.columns.is_unique
        for frame in raw.values():
            assert frame.index.is_unique and frame.index.is_monotonic_increasing
        scores = factors(close, volume, eligible, market, registry)
        # Independent pandas arithmetic checks the selected native formula ports.
        expected = {"qlib158_ma20": -close.rolling(20).mean() / close,
                    "qlib158_std20": -close.rolling(20).std(ddof=1) / close}
        if market == "HK":
            expected["qlib158_vma20"] = -volume.rolling(20).mean() / (volume + 1e-12)
        for name, frame in expected.items():
            observed = scores[name]
            error = float((observed - frame).abs().max().max())
            assert error < 1e-9, (name, error)
            formula_checks.append({"market": market, "factor": name, "maximum_error": error})
        cutoff = pd.Timestamp(rules["replay_split"])
        changed, changed_volume = close.copy(), volume.copy()
        changed.loc[cutoff:] *= np.linspace(1.2, 1.8, len(changed.loc[cutoff:]))[:, None]
        changed_volume.loc[cutoff:] *= 3
        alternate = factors(changed, changed_volume, eligible, market, registry)
        for name in scores:
            pd.testing.assert_frame_equal(scores[name].loc[:cutoff].iloc[:-1], alternate[name].loc[:cutoff].iloc[:-1])
        q = volume.loc[rules["start"]:rules["end"]]
        quality[market] = {"price_rows": len(close), "assets": len(close.columns), "missing_price_cells": int(close.isna().sum().sum()),
                           "volume_cells_in_account_window": q.size, "volume_positive_cells": int(q.gt(0).sum().sum()),
                           "volume_zero_cells": int(q.eq(0).sum().sum()), "volume_missing_cells": int(q.isna().sum().sum()),
                           "volume_positive_fraction": float(q.gt(0).sum().sum() / q.size),
                           "full3_status": "admitted_for_pilot" if market == "HK" else "BLOCKED_MISSING_EQUITY_VOLUME",
                           "first": str(close.index[0].date()), "last": str(close.index[-1].date()),
                           "duplicates": 0, "prefix_perturbation_passed": True,
                           "latest_input_is_not_current": True}
        folder = out / market
        folder.mkdir()
        events = config[market.lower() + "_corporate_actions"]
        for horizon in protocol["horizons"]:
            decisions, _ = decision_calendar(close.index, rules["start"], horizon)
            positions = close.index.get_indexer(decisions)
            sample = close.index[positions[positions + horizon < len(close)]]
            sample = sample[sample <= pd.Timestamp(rules["end"])]
            labels = forward_labels(close, horizon, events).reindex(sample)
            common = labels.notna()
            for f in scores.values():
                common &= f.reindex(sample).notna()
            labels = labels.where(common)
            ends = pd.Series(close.index, index=close.index).shift(-horizon).reindex(sample)
            splits = {"all": pd.Series(True, index=sample), "train": ends.lt(cutoff),
                      "replay": pd.Series(sample >= cutoff, index=sample)}
            for split, selection in splits.items():
                target = folder / f"diagnostics/{horizon}/{split}"
                target.mkdir(parents=True)
                selected_labels = labels.loc[selection]
                rpath = target / "returns.csv"
                selected_labels.to_csv(rpath)
                for name, frame in scores.items():
                    fpath = target / f"{name}.csv"
                    feature = frame.reindex(sample).where(common).loc[selection]
                    feature.to_csv(fpath)
                    artifact = target / "artifacts/factor" / name
                    result = json.loads(FactorAnalysisTool().execute(factor_csv=str(fpath), return_csv=str(rpath),
                                                                   output_dir=str(artifact), n_groups=5))
                    count = result.get("ic_count", 0)
                    passed = result.get("status") == "ok" and count >= 12 and result["ic_mean"] >= .03 and result["ir"] >= .5 and result["ic_positive_ratio"] >= .55
                    if result.get("status") == "ok":
                        # Verify the exact serialized inputs consumed by the tool;
                        # decimal round-tripping can change near-tie ranks.
                        consumed_feature = pd.read_csv(fpath, index_col=0, parse_dates=True)
                        consumed_labels = pd.read_csv(rpath, index_col=0, parse_dates=True)
                        native = pd.read_csv(artifact / "ic_series.csv", index_col=0, parse_dates=True).iloc[:, 0]
                        for date, value in native.items():
                            valid = consumed_feature.loc[date].notna() & consumed_labels.loc[date].notna()
                            expected_ic = spearmanr(consumed_feature.loc[date, valid], consumed_labels.loc[date, valid]).statistic
                            err = abs(float(value) - float(expected_ic))
                            assert err < 1e-10
                            max_ic_error = max(max_ic_error, err)
                    receipts.append({"market": market, "factor": name, "horizon": horizon, "split": split,
                                     "result": result, "descriptive_gate": bool(passed), "factor_csv": str(fpath),
                                     "returns_csv": str(rpath), "factor_sha256": sha(fpath), "return_sha256": sha(rpath)})
        decisions, executions = decision_calendar(close.index, rules["start"], 21)
        decisions = decisions[decisions <= pd.Timestamp(rules["end"])]
        executions = executions[:len(decisions)]
        fields = [f"score_21_{policy}" for policy in rules["policies"]] + ["decision_21"]
        sources = []
        for symbol, original in raw.items():
            frame = original[["open", "high", "low", "close", "volume"]].copy()
            for policy in rules["policies"]:
                frame[f"score_21_{policy}"] = scores[policy][symbol].reindex(frame.index) if symbol in close.columns else np.nan
            frame["decision_21"] = frame.index.isin(decisions).astype(int)
            path = folder / "inputs" / f"{symbol}.csv"
            path.parent.mkdir(exist_ok=True)
            frame.to_csv(path, index_label="date")
            sources.append({"symbol": symbol, "type": "csv", "path": str(path), "columns": {f: f for f in fields}})
        bridge = folder / "data_bridge.yaml"
        bridge.write_text(yaml.safe_dump({"sources": sources}))
        save(folder / "base_config.json", config)
        prepared[market] = {"bridge": str(bridge), "bridge_sha256": sha(bridge), "base_config": str(folder / "base_config.json"),
                            "base_config_sha256": sha(folder / "base_config.json"),
                            "calendars": {"21": {"decisions": [str(d.date()) for d in decisions], "executions": [str(d.date()) for d in executions]}},
                            "input_hashes": {x["path"]: sha(x["path"]) for x in sources}}
        save(out / "factor_receipts.json", receipts)
        print("PREPARED", market, "calls", len(receipts), flush=True)
    save(out / "data_quality.json", quality)
    save(out / "prepared.json", {"protocol_sha256": sha(HERE / "protocol.json"), "source_and_input_hashes": hashes,
                                 "markets": prepared, "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()})
    save(out / "verification.json", {"formula_checks": formula_checks, "maximum_independent_ic_error": max_ic_error,
                                     "prefix_causality": True, "independent_oos": False})
    save(HERE / "screen_summary.json", {"batch": str(out), "calls": len(receipts), "data_quality": quality,
                                        "verification": read(out / "verification.json"),
                                        "primary_results": [r for r in receipts if r["split"] == "all"],
                                        "failures": [r for r in receipts if r["result"].get("status") != "ok"]})


if __name__ == "__main__":
    main()
