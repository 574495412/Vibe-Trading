"""Evaluate the frozen direction model on the separate 2024 calendar."""

from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from crypto_tail_decomposition_20261126_v1 import study as frozen
from crypto_tail_decomposition_20261126_v1.study import (
    AGENT, COST, DAY, DIRECTION, LINEAR, Registry, checked, native_review, read, receipt, write,
)


REVERSAL = "core_crypto_day_reversal_control"
START = pd.Timestamp("2024-01-01", tz="UTC")
END = pd.Timestamp("2025-01-01", tz="UTC")
SOURCE = (
    AGENT.parents[1] / "freqtrade/user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
    / "annual_2025/factor_2024/input.json"
)
FACTOR_IDS = (DIRECTION, LINEAR, REVERSAL)


def daily_input(source):
    grid = pd.date_range(pd.Timestamp(source["start"]) - 30 * DAY, END - DAY, freq="D")
    assert not source["missing_rank_dates"] and pd.Timestamp(source["end_exclusive"]) == END
    closes, opens = {}, {}
    for pair in sorted(source["daily_sources"]):
        rows = read(checked(source["daily_sources"][pair]))
        if not rows:
            continue
        dates = pd.to_datetime([int(row[0]) for row in rows], unit="ms", utc=True)
        assert dates.is_unique and dates.is_monotonic_increasing
        valid = np.asarray([float(row[5]) > 0 for row in rows], dtype=bool)
        closes[pair] = pd.Series([float(row[4]) for row in rows], index=dates + DAY).where(valid).reindex(grid)
        opens[pair] = pd.Series([float(row[1]) for row in rows], index=dates).where(valid).reindex(grid)
    assert all(set(row["pairs"]) <= closes.keys() for row in source["days"].values())
    membership = pd.DataFrame(
        [dict.fromkeys(source["days"].get(date.date().isoformat(), {}).get("pairs", []), 1) for date in grid],
        index=grid,
    ).reindex(columns=closes.keys()).fillna(0)
    assert membership.loc[source["start"]:].sum(axis=1).eq(80).all()
    close = pd.DataFrame(closes, index=grid)
    open_ = pd.DataFrame(opens, index=grid)
    assert (close.gt(0).equals(close.notna()) and open_.gt(0).equals(open_.notna()))
    return {"close": close, "members": membership}, open_


def evaluate_tails(scores, labels):
    samples = {name: {side: [] for side in ("long", "short")} for name in (DIRECTION, REVERSAL)}
    dates = []
    daily_diffs = []
    for day, prices in labels.iterrows():
        rankings = {}
        for name in samples:
            row = scores[name].loc[day].dropna()
            if len(row) < 16:
                break
            ordered = row.sort_values(ascending=False, kind="stable")
            rankings[name] = (prices.loc[ordered.index[:8]].to_numpy(),
                              prices.loc[ordered.iloc[-8:].index].to_numpy())
        if len(rankings) != len(samples) or not all(np.isfinite(np.hstack(x)).all() for x in rankings.values()):
            continue
        dates.append(day)
        daily = {}
        for name, (long_side, short_side) in rankings.items():
            long = (1 + long_side) * (1 - COST) / (1 + COST) - 1
            short = -short_side - COST * (2 + short_side)
            samples[name]["long"].extend(long)
            samples[name]["short"].extend(short)
            daily[name] = (long.mean() + short.mean()) / 2
        daily_diffs.append(daily[DIRECTION] - daily[REVERSAL])

    def as_stats(values):
        array = np.asarray(values)
        if not len(array):
            return None
        return {"observations": len(array), "up_5pct": float((array >= .05).mean()),
                "down_5pct": float((array <= -.05).mean()), "mean": float(array.mean()),
                "median": float(np.median(array))}

    return {"complete_dates": len(dates), "paired_daily_price_difference": float(np.mean(daily_diffs))
            if daily_diffs else None,
            "sleeves": {name: {side: as_stats(values) for side, values in sides.items()}
                        for name, sides in samples.items()}}


def main():
    previous = frozen.HERE / "freeze.json"
    for row in read(previous)["sources"]:
        checked(row)
    protocol = HERE / "protocol.json"
    suite = HERE / "diagnostics"
    suite.mkdir(exist_ok=False)
    core = suite / "zoo/core"
    core.mkdir(parents=True)
    for name in ("crypto_forecast_direction", "crypto_forecast_mean", "crypto_day_reversal_control"):
        origin = HERE if name.endswith("control") else frozen.HERE / "zoo/core"
        shutil.copyfile(origin / f"{name}.py", core / f"{name}.py")
    write(HERE / "freeze.json", {
        "protocol": receipt(protocol), "input": receipt(SOURCE), "earlier_method": receipt(previous),
        "self": receipt(Path(__file__)), "native_definitions": [receipt(path) for path in sorted(core.glob("*.py"))],
        "economics_observed_at_freeze": False,
    })
    source = read(SOURCE)
    checked(source["source_builder"])
    panel, open_ = daily_input(source)
    matrix = frozen.feature_matrix({"historical_schedule": receipt(SOURCE)}, panel)
    labels = open_.shift(-2).div(open_.shift(-1)) - 1
    frozen.FORECAST_START = START  # Same pinned procedure, with the explicitly frozen calendar anchor.
    forecasts, folds = frozen.train_monthly(matrix, labels)
    write(suite / "forecast_clocks.json", {"folds": folds})
    inputs = {name: forecasts[name].unstack().reindex_like(panel["close"]) for name in ("plain_up", "mean")}
    registry = Registry(zoo_root=suite / "zoo")
    scores = {name: registry.compute(name, {"close": panel["close"], **inputs}) for name in FACTOR_IDS}
    support = scores[DIRECTION].notna() & scores[LINEAR].notna() & scores[REVERSAL].notna()
    scores = {name: values.where(support) for name, values in scores.items()}
    calendar = labels.index[(labels.index >= START) & (labels.index + 2 * DAY < END)]
    assert len(calendar) == 364 and len(folds) == 12
    quarters = {f"Q{q}": calendar[calendar.quarter == q] for q in range(1, 5)}
    cohorts = {"full": calendar, "first_half": calendar[calendar.month <= 6],
               "second_half": calendar[calendar.month >= 7], **quarters}
    metrics, tails = {name: {} for name in FACTOR_IDS}, {}
    for label, dates in cohorts.items():
        target = suite / f"{label}_labels.csv.gz"
        values = labels.loc[dates]
        values.where(support.loc[dates]).to_csv(target, compression="gzip")
        for name, score in scores.items():
            metrics[name][label] = native_review(suite / name / label, score.loc[dates], target)
        tails[label] = evaluate_tails(scores, values)
        print("native evaluation", label, flush=True)
    full = metrics[DIRECTION]["full"]
    shelf = tails["full"]["sleeves"]
    better_tails = all(shelf[DIRECTION][side] is not None and shelf[REVERSAL][side] is not None
                       and shelf[DIRECTION][side]["up_5pct"] > shelf[REVERSAL][side]["up_5pct"]
                       and shelf[DIRECTION][side]["down_5pct"] <= shelf[REVERSAL][side]["down_5pct"]
                       and shelf[DIRECTION][side]["median"] >= shelf[REVERSAL][side]["median"]
                       for side in ("long", "short"))
    passed = bool(full["status"] == "ok" and full["ic_mean"] > .03 and full["ir"] > .5
                  and full["ic_positive_ratio"] > .55
                  and all(full["ic_mean"] > metrics[name]["full"]["ic_mean"] for name in (LINEAR, REVERSAL))
                  and all(metrics[DIRECTION][half]["ic_mean"] > 0 for half in ("first_half", "second_half"))
                  and better_tails)
    write(HERE / "result.json", {"predictive": metrics, "tails": tails, "advance": passed,
          "factor_analysis_runs": len(FACTOR_IDS) * len(cohorts), "registry": registry.health(),
          "funded_accounts": 0, "orders_enabled": False})
    print({name: result["full"].get("ic_mean") for name, result in metrics.items()},
          tails["full"], passed)


if __name__ == "__main__":
    main()
