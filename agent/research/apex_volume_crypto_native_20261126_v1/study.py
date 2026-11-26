"""Evaluate the frozen APEX hypothesis with Vibe-Trading's native factor tools."""

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]
sys.path.insert(0, str(AGENT))

from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


PARENT = AGENT.parents[1] / "freqtrade/research/crypto/nfi80_online_baseline_20261125_v1/plan.json"
FEATURES = ("core_apex_breakout", "core_apex_volume_breakout")
FIELDS = ["high", "low", "close", "volume"]


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def read(path):
    return Path(path).read_text()


def receipt(path):
    return {"path": str(path), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def checked(record):
    path = Path(record["path"])
    assert receipt(path) == record, f"Frozen source differs: {path.name}"
    return path


def input_panels(parent, connection, start, stop):
    admitted = json.loads(read(checked(parent["data_receipts"])))
    schedule = json.loads(read(checked(parent["historical_schedule"])))
    base = Path(parent["datadir"])
    pairs = sorted(schedule["union"])
    assert set(pairs) == set(parent["pairs"])
    decisions = pd.date_range(start, stop.floor("4h"), freq="4h")
    positions = decisions + pd.Timedelta(minutes=5)
    panels = {field: {} for field in FIELDS}
    outcomes = {"4h": {}, "24h": {}}
    sources = {}
    for pair in pairs:
        stem = pair.replace("/", "_").replace(":", "_")
        for frequency in ("4h", "5m"):
            key = f"futures/{stem}-{frequency}-futures.feather"
            sources[key] = {"path": str(base / key), "sha256": admitted[key]}
            checked(sources[key])
        frame = pd.read_feather(base / f"futures/{stem}-4h-futures.feather").set_index("date")
        assert frame.index.is_monotonic_increasing and frame.index.is_unique
        for field in FIELDS:
            panels[field][pair] = frame[field].set_axis(frame.index + pd.Timedelta(hours=4))
        price = pd.read_feather(
            base / f"futures/{stem}-5m-futures.feather", columns=["date", "open"],
        ).set_index("date").open
        initial = price.reindex(positions).to_numpy()
        for label in outcomes:
            final_time = positions + pd.Timedelta(label)
            final = price.reindex(final_time).to_numpy()
            values = np.full(len(decisions), np.nan)
            valid = (initial > 0) & (final > 0) & (final_time <= stop)
            values[valid] = final[valid] / initial[valid] - 1
            outcomes[label][pair] = values
    bars = {field: pd.DataFrame(columns).sort_index() for field, columns in panels.items()}
    grid = pd.date_range(bars["close"].index.min(), decisions[-1], freq="4h")
    bars = {field: value.reindex(grid) for field, value in bars.items()}
    membership = pd.DataFrame(
        [dict.fromkeys(schedule["days"][d.date().isoformat()]["pairs"], True) for d in decisions],
        index=decisions,
    ).reindex(columns=pairs).eq(True)
    returns = {label: pd.DataFrame(values, index=decisions).where(membership)
               for label, values in outcomes.items()}
    write(connection, {"schedule": parent["historical_schedule"], "files": sources})
    return bars, membership, returns


def review(factor, returns, slice_dates, path):
    path.mkdir(parents=True, exist_ok=False)
    scores, labels = path / "factor.csv.gz", path / "forward.csv.gz"
    factor.loc[slice_dates].to_csv(scores, compression="gzip")
    returns.loc[slice_dates].to_csv(labels, compression="gzip")
    evidence = json.loads(FactorAnalysisTool().execute(
        factor_csv=str(scores), return_csv=str(labels), output_dir=str(path),
        n_groups=2, group_values=[0, 1],
    ))
    paired = factor.loc[slice_dates].where(returns.loc[slice_dates].notna())
    evidence["signal_cells_with_labels"] = int(paired.eq(1).sum().sum())
    evidence["signal_times_with_labels"] = int(paired.eq(1).any(axis=1).sum())
    write(path / "native_result.json", evidence)
    return evidence


def tails(values, mask):
    observed = values.where(mask).stack().to_numpy()
    if not len(observed):
        return {"cells": 0, "median": None, "p90": None, "positive_fraction": None}
    return {"cells": len(observed), "median": float(np.median(observed)),
            "p90": float(np.quantile(observed, .9)), "positive_fraction": float(np.mean(observed > 0))}


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    plan = json.loads(read(PARENT))
    research = json.loads(read(HERE / "protocol.json"))
    start, split, stop = map(pd.Timestamp, research["segments"])
    assert start == pd.Timestamp(plan["start"]) and stop == pd.Timestamp(plan["comparison_end"])
    files = [
        HERE / "protocol.json", Path(__file__), PARENT,
        *(HERE / "sources").iterdir(), *(HERE / "zoo/core").glob("*.py"),
        AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
        AGENT / "src/tools/factor_analysis_tool.py",
    ]
    write(HERE / "freeze.json", {"files": [receipt(path) for path in sorted(files)],
                                 "data_receipts": plan["data_receipts"], "economics_observed": False})
    panel, membership, returns = input_panels(plan, output / "input_receipts.json", start, stop)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(FEATURES) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel).reindex(membership.index).where(membership)
              for name in FEATURES}
    control, candidate = (scores[name] for name in FEATURES)
    assert not (candidate.eq(1) & ~control.eq(1)).any().any()
    clock = membership.index
    end_label = clock + pd.Timedelta(hours=4, minutes=5)
    windows = {"full": clock[end_label <= stop], "h1": clock[end_label <= split],
               "h2": clock[(clock >= split) & (end_label <= stop)]}
    results = {name: {label: review(value, returns["4h"], selected, output / name / label)
                      for label, selected in windows.items()} for name, value in scores.items()}
    full, h1, h2 = (results[FEATURES[1]][window] for window in ("full", "h1", "h2"))
    advance = bool(
        all(row["status"] == "ok" for row in (full, h1, h2))
        and full["ic_mean"] > .03 and full["ir"] > .5 and full["ic_positive_ratio"] > .55
        and full["ic_count"] >= 40 and h1["ic_mean"] > 0 and h2["ic_mean"] > 0
    )
    report = {
        "registry": registry.health(), "native_factor_analysis_calls": 6, "predictive": results,
        "next_24h_labels": {"confirmed": tails(returns["24h"], candidate.eq(1)),
                            "unconfirmed": tails(returns["24h"], control.eq(1) & candidate.eq(0))},
        "advance": advance, "funded_accounts": 0, "bench_records": 0, "orders_enabled": False,
    }
    write(HERE / "result.json", report)
    print(json.dumps({name: {label: {k: row.get(k) for k in (
        "status", "ic_mean", "ir", "signal_cells_with_labels",
    )} for label, row in values.items()} for name, values in results.items()}, indent=2))
    print("advance:", advance, "24h descriptive tail:", report["next_24h_labels"])


if __name__ == "__main__":
    main()
