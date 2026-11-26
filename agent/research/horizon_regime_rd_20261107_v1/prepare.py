"""Frozen input preparation and native factor_analysis batch (no account simulator)."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "agent"))
from src.factors.horizon_research import (
    apply_weights, causal_regime_weights, decision_calendar, equal_rank_blend, forward_labels, market_states, validate_panel,
)
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def read(path):
    return json.loads(Path(path).read_text())


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_inputs(market):
    prior = HERE.parent / "high52_momentum_native_20261106_v1"
    folder = prior / "inputs" / market
    prep = read(prior / "prepared.json")
    hashes = {}
    for file in (folder / "total_return.csv", folder / "eligible.csv"):
        assert sha(file) == prep["input_hashes"][str(file)]
        hashes[str(file)] = sha(file)
    close = pd.read_csv(folder / "total_return.csv", index_col=0, parse_dates=True)
    mask = pd.read_csv(folder / "eligible.csv", index_col=0, parse_dates=True)
    mask = mask.reindex(index=close.index, method="ffill").reindex(columns=close.columns).fillna(False).astype(bool)
    if market == "US":
        base = HERE.parent / "topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1"
        records = read(base / "accounts.json")
        rows = [x for x in records if x["cost"] == "standard" and x["claim"] == "gross"]
        (row,) = rows
        spy_path = next(Path(p) for p in read(base / "candidate_inputs.json")["acceleration_filing"]["extra_input_hashes"] if p.endswith("/inputs/SPY.US.csv"))
        spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
        hashes[str(spy_path)] = sha(spy_path)
    else:
        base = HERE.parent / "expanded_hk_pool_native_20261106_v1"
        records = read(base / "runtime/main_v1/accounts.json")
        (row,) = [x for x in records if x["name"] == "REV" and x["cost"] == "standard" and x["claim"] == "gross"]
        (price,) = [x for x in read(base / "prepared.json")["prices"] if x["symbol"] == "2800.HK"]
        spy_path = Path(price["path"])
        assert sha(spy_path) == price["sha256"]
        spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).tri
        hashes[str(spy_path)] = sha(spy_path)
    assert row["status"] == "ok" and row["bench"]["status"] == "recorded"
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    # Authenticate archived configuration and raw bridge bytes against their
    # owning run, rather than interpreting an old README as current evidence.
    provenance = read(run / "research_provenance.json")
    assert sha(run / "config.json") == provenance["config_sha256"]
    assert sha(run / "data_bridge.yaml") == provenance["bridge_sha256"]
    for path in (run / "config.json", run / "data_bridge.yaml", run / "research_provenance.json"):
        hashes[str(path)] = sha(path)
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    raw = {}
    for source in sources:
        path = Path(source["path"])
        raw[source["symbol"]] = pd.read_csv(path, index_col=0, parse_dates=True)
        hashes[str(path)] = sha(path)
    return close, mask, spy.reindex(close.index), config, raw, hashes


def compute_scores(close, eligible, protocol):
    registry = Registry()
    result = {}
    for name in protocol["factor_ids"]:
        panel = {"close": close}
        if name == "core_momentum_252_21":
            # close is already an explicitly frozen total-return index.
            # Identity actions avoid counting the same cash flow twice.
            panel.update(cash_dividend=close * 0.0, split_ratio=close * 0.0 + 1.0)
        result[name] = registry.compute(name, panel).where(eligible)
    common = eligible.copy()
    for frame in result.values():
        common &= frame.notna()
    return {name: frame.where(common) for name, frame in result.items()}


def policies(scores, labels, state, decisions, horizon, protocol):
    blends = protocol["fixed_blends"]
    key = "short" if horizon <= 10 else "medium" if horizon == 21 else "long"
    fixed = equal_rank_blend(scores, blends[key])
    stage = fixed.copy()
    for name, components in {
        "trend": blends["medium"], "range": blends["short"],
        "risk": ["core_low_volatility_63", "core_risk_adjusted_momentum_252_21"],
    }.items():
        dates = state.index[state.eq(name).fillna(False)]
        stage.loc[dates] = equal_rank_blend(scores, components).loc[dates]
    weights, log = causal_regime_weights(scores, labels, state, decisions, horizon)
    learned = apply_weights(scores, weights, fixed)
    return {"fixed": fixed.reindex(decisions), "stage": stage.reindex(decisions), "learned": learned}, weights, log


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / "protocol.json")
    save(out / "protocol.json", protocol)
    start_time = time.monotonic()
    receipts, prepared, profiles = [], {}, {}
    registry = Registry()
    source_paths = [ROOT / "agent/src/factors/horizon_research.py", Path(__file__),
                    ROOT / "agent/src/factors/registry.py", ROOT / "agent/src/factors/factor_analysis_core.py",
                    ROOT / "agent/src/tools/factor_analysis_tool.py", ROOT / "agent/src/factors/base.py"]
    source_paths += [Path(importlib.util.find_spec(registry.get(name).module_path).origin) for name in protocol["factor_ids"]]
    hashes = {str(p): sha(p) for p in source_paths + [HERE / "protocol.json"]}
    for market, rules in protocol["markets"].items():
        close, eligible, spy, config, raw, input_hashes = load_inputs(market)
        hashes.update(input_hashes)
        validate_panel(close)
        for frame in raw.values():
            validate_panel(frame[["open", "high", "low", "close", "volume"]])
        scores = compute_scores(close, eligible, protocol)
        state = market_states(spy).state
        events = config[market.lower() + "_corporate_actions"]
        market_out = out / market
        market_out.mkdir()
        profiles[market] = {
            "rows": len(close), "assets": len(close.columns), "first": str(close.index[0].date()),
            "last": str(close.index[-1].date()), "missing_prices": int(close.isna().sum().sum()),
            "nonpositive_prices": int(close.le(0).sum().sum()), "duplicate_dates": int(close.index.duplicated().sum()),
            "duplicate_assets": int(close.columns.duplicated().sum()),
            "cohort_scope": rules["cohort"], "eligibility": "previous observed monthly mask carried forward; never backward filled",
            "action_kinds": pd.Series([e["kind"] for e in events]).value_counts().to_dict(),
            "state_counts": state.loc[rules["start"]:rules["end"]].value_counts(dropna=False).to_dict(),
            "raw_zero_volume_cells": sum(int(f.volume.eq(0).sum()) for f in raw.values()),
            "data_freshness": "frozen through 2026-09-30, historical research only",
        }
        # Recompute the entire causal pipeline after perturbing only the future.
        cutoff = pd.Timestamp(rules["replay_split"])
        changed = close.copy()
        changed.loc[cutoff:] *= np.linspace(1.25, 1.8, len(changed.loc[cutoff:]))[:, None]
        alternate_scores = compute_scores(changed, eligible, protocol)
        changed_spy = spy.copy()
        changed_spy.loc[cutoff:] *= 0.5
        alternate_state = market_states(changed_spy).state
        for name, frame in scores.items():
            pd.testing.assert_frame_equal(frame.loc[frame.index < cutoff], alternate_scores[name].loc[frame.index < cutoff])
        pd.testing.assert_series_equal(state.loc[state.index < cutoff], alternate_state.loc[state.index < cutoff])
        output_signals, calendars = {}, {}
        for horizon in protocol["horizons"]:
            decisions, executions = decision_calendar(close.index, rules["start"], horizon)
            labels = forward_labels(close, horizon, events)
            composed, weights, log = policies(scores, labels, state, decisions, horizon, protocol)
            alternate, w2, _ = policies(alternate_scores, forward_labels(changed, horizon, events), alternate_state,
                                        decisions, horizon, protocol)
            prefix = decisions[decisions < cutoff]
            pd.testing.assert_frame_equal(weights.loc[prefix], w2.loc[prefix])
            for name in composed:
                pd.testing.assert_frame_equal(composed[name].loc[prefix], alternate[name].loc[prefix])
            folder = market_out / str(horizon)
            folder.mkdir()
            weights.to_csv(folder / "weights.csv")
            log.to_csv(folder / "learning_log.csv")
            calendars[str(horizon)] = {"decisions": [str(d.date()) for d in decisions], "executions": [str(d.date()) for d in executions]}
            if horizon in protocol["native_account_horizons"]:
                for name, frame in composed.items():
                    output_signals[f"score_{horizon}_{name}"] = frame
            for offset in (0, horizon // 2):
                positions = close.index.get_indexer(decisions) + offset
                sample = close.index[positions[positions + horizon < len(close)]]
                sample = sample[sample <= pd.Timestamp(rules["end"])]
                # Alternate offsets need weights fitted at those observed dates,
                # not a future interpolation of the primary decision calendar.
                sampled, _, _ = policies(scores, labels, state, sample, horizon, protocol)
                features = {**{n: f.reindex(sample) for n, f in scores.items()}, **sampled}
                common = labels.reindex(sample).notna()
                for frame in features.values():
                    common &= frame.notna()
                aligned_labels = labels.reindex(sample).where(common)
                ends = pd.Series(close.index, index=close.index).shift(-horizon).reindex(sample)
                splits = {
                    "all": pd.Series(True, index=sample),
                    "trend": state.reindex(sample).eq("trend").fillna(False),
                    "range": state.reindex(sample).eq("range").fillna(False),
                    "risk": state.reindex(sample).eq("risk").fillna(False),
                    "train": ends.lt(cutoff), "replay": pd.Series(sample >= cutoff, index=sample),
                }
                for split, selection in splits.items():
                    target = folder / f"offset_{offset}" / split
                    target.mkdir(parents=True)
                    return_path = target / "returns.csv"
                    selected = aligned_labels.loc[selection]
                    selected.to_csv(return_path)
                    for name, frame in features.items():
                        factor_path = target / f"{name}.csv"
                        frame.where(common).loc[selection].to_csv(factor_path)
                        result = read_json_tool(FactorAnalysisTool(), factor_path, return_path, target / "artifacts/factor" / name)
                        count = result.get("ic_count", 0)
                        passes = (result.get("status") == "ok" and count >= 12 and result["ic_mean"] >= 0.03
                                  and result["ir"] >= 0.5 and result["ic_positive_ratio"] >= 0.55)
                        receipts.append({"market": market, "horizon": horizon, "offset": offset, "split": split,
                                         "factor": name, "label_cells": int(selected.notna().sum().sum()),
                                         "factor_sha256": sha(factor_path), "return_sha256": sha(return_path),
                                         "result": result, "descriptive_gate": passes})
            save(out / "factor_receipts.json", receipts)
            print("SCREEN", market, horizon, "calls", len(receipts), flush=True)
        # One immutable per-symbol data bridge serves every policy and cost.
        input_folder = market_out / "inputs"
        input_folder.mkdir()
        sources = []
        fields = sorted(output_signals) + [f"decision_{h}" for h in protocol["native_account_horizons"]]
        for symbol, frame in raw.items():
            frame = frame[["open", "high", "low", "close", "volume"]].copy()
            for field, panel in output_signals.items():
                if symbol in panel:
                    frame[field] = panel[symbol].reindex(frame.index)
                else:
                    frame[field] = np.nan  # corporate-action child/benchmark is not a stock candidate
            for horizon in protocol["native_account_horizons"]:
                frame[f"decision_{horizon}"] = frame.index.isin(pd.to_datetime(calendars[str(horizon)]["decisions"])).astype(int)
            path = input_folder / f"{symbol}.csv"
            frame.to_csv(path, index_label="date")
            sources.append({"symbol": symbol, "type": "csv", "path": str(path), "columns": dict(zip(fields, fields))})
        bridge = market_out / "data_bridge.yaml"
        bridge.write_text(yaml.safe_dump({"sources": sources}))
        save(market_out / "base_config.json", config)
        market_states(spy).to_csv(market_out / "states.csv")
        prepared[market] = {
            "bridge": str(bridge), "bridge_sha256": sha(bridge), "base_config": str(market_out / "base_config.json"),
            "base_config_sha256": sha(market_out / "base_config.json"), "calendars": calendars,
            "input_hashes": {x["path"]: sha(x["path"]) for x in sources},
            "prefix_perturbation_verified": True,
        }
    save(out / "data_quality.json", profiles)
    save(out / "prepared.json", {
        "protocol_sha256": sha(HERE / "protocol.json"), "source_and_input_hashes": hashes,
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "markets": prepared, "factor_calls": len(receipts), "elapsed_seconds": time.monotonic() - start_time,
        "independent_oos": False,
    })
    save(HERE / "screen_summary.json", {
        "batch": str(out), "native_factor_calls": len(receipts),
        "successful": sum(x["result"]["status"] == "ok" for x in receipts),
        "failed": [dict(market=x["market"], horizon=x["horizon"], split=x["split"], offset=x["offset"],
                        factor=x["factor"], error=x["result"].get("error")) for x in receipts if x["result"]["status"] != "ok"],
        "primary_all_sample": [x for x in receipts if x["split"] == "all" and x["offset"] == 0],
        "data_quality": profiles,
    })
    print("PREPARED", len(receipts), "seconds", round(time.monotonic() - start_time, 1), flush=True)


def read_json_tool(tool, factor, labels, output):
    return json.loads(tool.execute(factor_csv=str(factor), return_csv=str(labels), output_dir=str(output), n_groups=5))


if __name__ == "__main__":
    main()
