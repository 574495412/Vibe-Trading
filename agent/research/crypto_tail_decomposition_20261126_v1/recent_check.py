"""Evaluate unchanged November models on the later daily-clock reserve."""

from pathlib import Path

import numpy as np
import pandas as pd

from study import (
    DAY, HERE, NAMES, OUTPUTS, PARENT, RANKING_2025, Registry, checked, feature_matrix,
    native_review, read, receipt, tail_snapshot, train_monthly, write,
)


def main():
    parent = read(PARENT)
    discovery = read(HERE / "freeze.json")
    for source in discovery["sources"]:
        checked(source)
    recent = Path(parent["datadir"]).parents[1] / "nfi80_extended_windows_20261126_v1"
    recent_path = recent / "coverage.json"
    verified = read(recent_path)
    fresh = read(checked(verified["schedule"]))
    start = pd.Timestamp(verified["start"])
    end = pd.Timestamp(verified["end_exclusive"])
    earlier = read(checked(parent["historical_schedule"]))
    annual = read(checked(read(RANKING_2025)["schedule"]))
    days = {**annual["days"], **earlier["days"], **fresh["days"]}
    assert len(days) == len(annual["days"]) + len(earlier["days"]) + len(fresh["days"])
    parent_end_ms = pd.Timestamp(parent["end"]).value // 1_000_000
    receiver = HERE / "recent_diagnostics"
    receiver.mkdir(exist_ok=False)
    source_index = receiver / "merged_daily_sources.json"
    files = {pair: entry["source"] for pair, entry in fresh["daily_sources"].items()}
    assert files.keys() == earlier["daily_sources"].keys()
    write(source_index, {"daily_sources": files})
    write(receiver / "freeze.json", {
        "own_source": receipt(Path(__file__)), "original_freeze": receipt(HERE / "freeze.json"),
        "recent_coverage": receipt(recent_path), "combined_daily_index": receipt(source_index),
        "reserve_start": start.isoformat(), "reserve_end_exclusive": end.isoformat(),
        "purpose": "No parameter changes and no account or promotion decision on the 14-label reserve.",
    })

    pairs = sorted(files)
    grid = pd.date_range(pd.Timestamp(min(days), tz="UTC") - 61 * DAY, end - DAY, freq="D")
    opens, closes = {}, {}
    for pair in pairs:
        old = [row for row in read(checked(earlier["daily_sources"][pair])) if int(row[6]) < parent_end_ms]
        fresh_rows = read(checked(files[pair]))
        assert fresh_rows[:len(old)] == old
        dates = pd.to_datetime([int(row[0]) for row in fresh_rows], unit="ms", utc=True)
        usable = np.array([float(row[5]) > 0 for row in fresh_rows])
        opens[pair] = pd.Series([float(row[1]) for row in fresh_rows], index=dates).where(usable).reindex(grid)
        closes[pair] = pd.Series([float(row[4]) for row in fresh_rows], index=dates + DAY).where(usable).reindex(grid)
    close = pd.DataFrame(closes, index=grid)
    open_ = pd.DataFrame(opens, index=grid)
    membership = pd.DataFrame(
        [dict.fromkeys(days.get(date.date().isoformat(), {}).get("pairs", []), 1) for date in grid],
        index=grid,
    ).reindex(columns=pairs).fillna(0)
    panel = {"close": close, "members": membership}
    matrix = feature_matrix({"historical_schedule": receipt(source_index)}, panel)
    labels = open_.shift(-2).div(open_.shift(-1)) - 1
    forecasts, folds = train_monthly(matrix, labels)
    assert folds[-1]["first_prediction"] == "2026-11-01T00:00:00+00:00"
    fixed_fold = read(HERE / "diagnostics/forecast_clocks.json")["folds"][-1]
    assert all(value == fixed_fold[key] for key, value in folds[-1].items() if key != "test_rows")
    registry = Registry(zoo_root=HERE / "zoo")
    raw = {name: forecasts[name].unstack().reindex_like(close) for name in OUTPUTS}
    available = grid[(grid >= start) & (grid + 2 * DAY < end)]
    assert len(available) == 14 and membership.loc[available].sum(axis=1).eq(80).all()
    scores = {name: registry.compute(name, {"close": close, **raw}).loc[available] for name in NAMES}
    labels = labels.loc[available]
    price_file = receiver / "labels.csv.gz"
    labels.to_csv(price_file, compression="gzip")
    result = {"predictions": {name: native_review(receiver / name, score, price_file) for name, score in scores.items()},
              "treatment": "Out-of-time factor labels on the later 14 eligible decision dates; frozen model; descriptive.",
              "same_november_fit_clock_and_training_rows": True, "tail": tail_snapshot(scores, labels),
              "registry": registry.health(), "funded_accounts": 0, "orders_enabled": False}
    write(receiver / "result.json", result)
    print({k: v.get("ic_mean") for k, v in result["predictions"].items()}, result["tail"])


if __name__ == "__main__":
    main()
