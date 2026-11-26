"""Evaluate a four-hour rebound screen with pinned native candles and factor tools."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from perp_discount_reversal_20261126_v1.study import (
    AGENT, FT, PARENT, Registry, checked, native_review, price_input, read, receipt, write,
)


HOUR = pd.Timedelta(hours=1)
DELAY = pd.Timedelta(minutes=5)
BTC = "BTC/USDT:USDT"
ANNUAL = (
    FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1/annual_2025"
    / "registrations/original-plan.json"
)
PLANS = {"2025": ANNUAL, "2026": PARENT}
COMBINATION = "core_crypto_panic_rebound"
CONTROLS = ("core_crypto_panic_loss", "core_crypto_panic_bounce")
FACTORS = (COMBINATION, *CONTROLS)
EXCEPTION_START = pd.Timestamp("2025-10-10", tz="UTC")
EXCEPTION_END = pd.Timestamp("2025-10-12", tz="UTC")


def symbol_file(pair, interval):
    stem = pair.replace("/", "_").replace(":", "_")
    return f"futures/{stem}-{interval}-futures.feather"


def loaded_bars(plan, fingerprints, pair, interval, field):
    relative = symbol_file(pair, interval)
    bars = price_input(checked({
        "path": str(Path(plan["datadir"]) / relative), "sha256": fingerprints[relative],
    }), [field, "volume"])
    assert np.isfinite(bars[[field, "volume"]]).all(axis=None)
    prices = bars[field].where(bars["volume"] > 0)
    assert (prices.dropna() > 0).all()
    return prices


def event_inputs(grid, series, membership):
    early = series.reindex(grid - 4 * HOUR).set_axis(grid)
    base = series.reindex(grid - HOUR).set_axis(grid)
    current = series.reindex(grid)
    shock = np.log(base.div(early)).where(membership)
    count = shock.count(axis=1)
    breadth = shock.le(np.log(.99)).sum(axis=1).div(count.where(count > 0))
    median_shock = shock.median(axis=1)
    eligible = count.ge(64) & median_shock.le(np.log(.975)) & breadth.ge(.70)
    dates = grid[eligible]
    loss = -shock.loc[dates]
    ended = np.log(current.loc[dates].div(base.loc[dates]))
    loss = loss.where(loss.ge(-np.log(.99)) & ended.notna())
    recovery = ended.div(loss)
    admitted = loss.count(axis=1).ge(16)
    return {
        "close": current.loc[dates].where(loss.notna()).loc[admitted],
        "loss": loss.loc[admitted],
        "recovery": recovery.loc[admitted],
    }, pd.DataFrame({"observed": count, "breadth": breadth, "median_shock": median_shock,
                     "shock_event": eligible})


def load_window(plan):
    start = pd.Timestamp(plan["start"])
    cutoff = pd.Timestamp(plan["comparison_end"])
    grid = pd.date_range(start, cutoff, freq="4h")
    grid = grid[grid + 4 * HOUR + DELAY <= cutoff]
    schedule = read(checked(plan["historical_schedule"]))["days"]
    fingerprints = read(checked(plan["data_receipts"]))
    assert all(len(row["pairs"]) == len(set(row["pairs"])) == 80 for row in schedule.values())
    assert all(pd.Timestamp(row["latest_input_close"]) < pd.Timestamp(key, tz="UTC")
               for key, row in schedule.items())
    grid_days = grid.strftime("%Y-%m-%d")
    pairs = sorted(set().union(*(set(schedule[key]["pairs"]) for key in grid_days)) - {BTC})
    assert set(pairs) <= set(plan["pairs"])
    membership = pd.DataFrame(
        [dict.fromkeys(schedule[key]["pairs"], True) for key in grid_days], index=grid,
    ).reindex(columns=pairs).eq(True)
    observed = {}
    for pair in pairs:
        closes = loaded_bars(plan, fingerprints, pair, "1h", "close")
        assert (closes.index == closes.index.floor("h")).all()
        observed[pair] = closes.set_axis(closes.index + HOUR)
    hourly = pd.DataFrame(observed).sort_index()
    panel, events = event_inputs(grid, hourly, membership)
    boundary = grid[len(grid) // 2]
    prefix, prefix_events = event_inputs(grid[grid <= boundary], hourly.loc[:boundary],
                                        membership.loc[:boundary])
    pd.testing.assert_frame_equal(prefix_events, events.loc[:boundary], check_exact=True)
    for key, frame in panel.items():
        pd.testing.assert_frame_equal(prefix[key], frame.loc[:boundary], check_exact=True)
    assert panel["loss"].notna().equals(panel["recovery"].notna())
    assert (panel["loss"].stack() > 0).all()
    dates = panel["loss"].index
    label_columns = {}
    for pair in pairs:
        if not panel["loss"][pair].notna().any():
            continue
        trades = loaded_bars(plan, fingerprints, pair, "5m", "open")
        assert (trades.index == trades.index.floor("5min")).all()
        entry = trades.reindex(dates + DELAY).set_axis(dates)
        exit_ = trades.reindex(dates + 4 * HOUR + DELAY).set_axis(dates)
        label_columns[pair] = exit_.div(entry).sub(1)
    labels = pd.DataFrame(label_columns, index=dates).reindex(columns=pairs)
    labels = labels.where(panel["loss"].notna())
    return panel, labels, events


def matched_tails(scores, labels):
    observations = {factor: [] for factor in FACTORS}
    matched = []
    missing = []
    for date, outcomes in labels.iterrows():
        benchmark = {factor: scores[factor].loc[date].nlargest(8, keep="first").index
                     for factor in FACTORS}
        samples = {factor: outcomes.loc[positions].to_numpy()
                   for factor, positions in benchmark.items()}
        if any(len(row) != 8 or not np.isfinite(row).all() for row in samples.values()):
            missing.append(date.isoformat())
            continue
        matched.append(date.isoformat())
        for factor, sample in samples.items():
            observations[factor].extend(sample)
    by_cost = {}
    for bps in (15, 8):
        cost = bps / 1e4
        results = {}
        for factor, sample in observations.items():
            price = (1 + np.asarray(sample)) * (1 - cost) / (1 + cost) - 1
            results[factor] = {
                "observations": len(price), "mean": float(price.mean()),
                "median": float(np.median(price)), "up_5pct": float((price >= .05).mean()),
                "down_5pct": float((price <= -.05).mean()),
            } if len(price) else None
        by_cost[str(bps)] = results
    return {"matched_clocks": matched, "missing_top_eight_endpoints": missing, "by_cost_bp": by_cost}


def evaluate(stats, tails):
    combined = stats[COMBINATION]["primary"]
    full_ic = combined.get("ic_mean") or 0
    gates = {
        "native_statuses": all(row.get("status") == "ok" for metrics in stats.values()
                               for key, row in metrics.items() if key != "exception"),
        "enough_matched_events": len(tails["primary"]["matched_clocks"]) >= 40 and all(
            len(tails[year]["matched_clocks"]) >= 10 for year in PLANS),
        "ic_floor": full_ic > .03,
        "ic_above_controls": all(full_ic > (stats[name]["primary"].get("ic_mean") or 0)
                                 for name in CONTROLS),
        "ir_floor": (combined.get("ir") or 0) > .50,
        "positive_ic_share": (combined.get("ic_positive_ratio") or 0) > .55,
        "positive_each_year": all((stats[COMBINATION][year].get("ic_mean") or 0) > 0 for year in PLANS),
    }
    for bps, scores in tails["primary"]["by_cost_bp"].items():
        a = scores[COMBINATION]
        gates[f"tails_{bps}bp"] = a is not None and all(
            a["up_5pct"] > scores[name]["up_5pct"] and a["mean"] > scores[name]["mean"]
            and a["down_5pct"] <= scores[name]["down_5pct"] for name in CONTROLS
        )
    return gates


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    zoo = HERE / "zoo"
    pins = [
        HERE / "protocol.json", Path(__file__), *PLANS.values(),
        HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
        AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
        AGENT / "src/tools/factor_analysis_tool.py", *sorted((zoo / "core").glob("*.py")),
    ]
    plans = {year: read(path) for year, path in PLANS.items()}
    write(HERE / "freeze.json", {
        "source_receipts": [receipt(path) for path in pins],
        "inputs": {year: {name: plan[name] for name in ("data_receipts", "historical_schedule")}
                   for year, plan in plans.items()},
        "economics_observed_at_freeze": False,
    })
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    windows = {}
    for year, plan in plans.items():
        features, labels, events = load_window(plan)
        scores = {factor: registry.compute(factor, features) for factor in FACTORS}
        support = scores[COMBINATION].notna()
        assert all(frame.notna().equals(support) for frame in scores.values())
        assert all(frame.index.equals(labels.index) for frame in scores.values())
        assert support.sum(axis=1).ge(16).all()
        events.to_csv(output / f"{year}_events.csv.gz", compression="gzip")
        excluded = ((labels.index - 4 * HOUR < EXCEPTION_END)
                    & (labels.index + 4 * HOUR + DELAY >= EXCEPTION_START))
        windows[year] = ({factor: frame.loc[~excluded] for factor, frame in scores.items()},
                         labels.loc[~excluded])
        if year == "2025":
            windows["exception"] = ({factor: frame.loc[excluded] for factor, frame in scores.items()},
                                     labels.loc[excluded])
        print(year, "events", len(labels), "exception", excluded.sum(), flush=True)
    windows["primary"] = (
        {factor: pd.concat([windows[year][0][factor] for year in PLANS]).sort_index(axis=1)
         for factor in FACTORS},
        pd.concat([windows[year][1] for year in PLANS]).sort_index(axis=1),
    )
    stats = {factor: {} for factor in FACTORS}
    tails = {}
    native_runs = 0
    for key, (scores, labels) in windows.items():
        tails[key] = matched_tails(scores, labels)
        returns = output / f"{key}_labels.csv.gz"
        labels.to_csv(returns, compression="gzip")
        for factor, frame in scores.items():
            if len(frame) < 2:
                stats[factor][key] = {"status": "insufficient_events", "events": len(frame)}
                continue
            stats[factor][key] = native_review(output / factor / key, frame, returns)
            native_runs += 1
    gates = evaluate(stats, tails)
    write(HERE / "result.json", {
        "predictive": stats, "tails": tails, "gates": gates, "advance": all(gates.values()),
        "native_factor_analysis_runs": native_runs, "causal_prefix_reproductions": len(PLANS),
        "funded_accounts": 0, "registry": registry.health(), "orders_enabled": False,
    })
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
