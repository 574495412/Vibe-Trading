"""Evaluate true event-anchored VWAP on confirmed breakouts."""

import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, Registry, checked, loaded_bars, native_review, read, receipt, write,
)

BASE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
YEARS = ("2024", "2025")
HOUR4 = pd.Timedelta(hours=4)
DAY = pd.Timedelta(days=1)
WINDOW = 24
LIFESPAN = 18
HORIZONS = {"24h": DAY, "72h": 3 * DAY}
FACTORS = tuple(f"core_crypto_avwap_{name}" for name in ("event", "close", "rolling"))
FIELDS = ("close", "event_vwap", "anchor_close", "rolling_vwap", "lagged_risk")


def references(prices):
    prior_high = prices.high.rolling(WINDOW).max().shift(1)
    prior_turnover = prices.quote.rolling(WINDOW).median().shift(1)
    event = prices.close.gt(prior_high) & prices.quote.ge(1.5 * prior_turnover)
    regime = event.cumsum()
    age = regime.groupby(regime).cumcount()
    cumulative = prices[["quote", "base"]].groupby(regime).cumsum()
    has_gap = prices.close.isna().groupby(regime).cumsum().gt(0)
    trailing = prices[["quote", "base"]].rolling(6).sum()
    risk = np.log(prices.close).diff().rolling(WINDOW).std().shift(1)
    support = regime.gt(0) & age.between(1, LIFESPAN) & ~has_gap & risk.gt(0) & trailing.base.gt(0)
    result = pd.DataFrame({
        "close": prices.close, "event_vwap": cumulative.quote.div(cumulative.base),
        "anchor_close": prices.close.where(event).ffill(),
        "rolling_vwap": trailing.quote.div(trailing.base), "lagged_risk": risk,
    }).where(support, axis=0)
    return result, event


def verify_features(prices, factors, flags, midpoint):
    truncated, prefix_flags = references(prices.loc[:midpoint])
    pd.testing.assert_frame_equal(factors.loc[:midpoint], truncated, check_exact=True)
    pd.testing.assert_series_equal(flags.loc[:midpoint], prefix_flags, check_exact=True)
    observed = factors.dropna().index
    for clock in observed[::max(1, len(observed) // 3)][:3]:
        anchor = flags.loc[:clock].loc[lambda s: s].index[-1]
        history = prices.loc[anchor - WINDOW * HOUR4:anchor - HOUR4]
        assert len(history) == WINDOW and prices.at[anchor, "close"] > history.high.max()
        assert prices.at[anchor, "quote"] >= 1.5 * np.median(history.quote)
        run = prices.loc[anchor:clock]
        assert 2 <= len(run) <= 19 and run.notna().all(axis=None)
        trailing = prices.loc[clock - 5 * HOUR4:clock]
        prior = prices.loc[clock - (WINDOW + 1) * HOUR4:clock - HOUR4, "close"]
        expected = [run.close.iloc[-1], run.quote.sum() / run.base.sum(), run.close.iloc[0],
                    trailing.quote.sum() / trailing.base.sum(), np.diff(np.log(prior)).std(ddof=1)]
        np.testing.assert_allclose(factors.loc[clock, list(FIELDS)], expected, rtol=1e-7, atol=1e-11)
    return min(len(observed), 3)


def yearly_inputs(plan, tape, year):
    start, stop = map(pd.Timestamp, (plan["start"], plan["end"]))
    last_tradable_clock = pd.Timestamp(plan["comparison_end"])
    assert start == pd.Timestamp(f"{year}-01-01", tz="UTC")
    assert stop == start + pd.DateOffset(years=1)
    assert last_tradable_clock == stop - DELAY
    warmup = start - (WINDOW + LIFESPAN + 2) * HOUR4
    full = pd.date_range(warmup + HOUR4, stop, freq="4h")
    days = pd.date_range(start, stop, inclusive="left", freq="D")
    midpoint = days[len(days) // 2]
    schedule = read(checked(plan["historical_schedule"]))["days"]
    snapshots = [schedule[clock.strftime("%Y-%m-%d")] for clock in days]
    for clock, snapshot in zip(days, snapshots, strict=True):
        assert len(set(snapshot["pairs"])) == 80
        assert pd.Timestamp(snapshot["latest_input_close"]) < clock
    pairs = sorted(set(plan["pairs"]) - {BTC})
    members = pd.DataFrame([dict.fromkeys(x["pairs"], True) for x in snapshots],
                           index=days).reindex(columns=pairs).eq(True)
    hashes = read(checked(plan["data_receipts"]))
    archive = pd.read_parquet(checked(tape["path"]))
    features = {name: {} for name in FIELDS}
    labels = {key: {} for key in HORIZONS}
    checks = dict(archives=0, prefix_checks=0, scalar_checks=0, native_close_checks=0)
    for position, pair in enumerate(pairs, start=1):
        bars = archive.loc[pair].reindex(full)
        panel, flags = references(bars)
        checks["archives"] += tape["archives_by_pair"][pair]
        checks["prefix_checks"] += 1
        checks["scalar_checks"] += verify_features(bars, panel, flags, midpoint)
        daily = panel.reindex(days).where(members[pair], axis=0)
        if daily.close.notna().any():
            native_close = loaded_bars(plan, hashes, pair, "4h", "close")
            native_settled = native_close.set_axis(native_close.index + HOUR4)
            traded = daily.close.dropna()
            np.testing.assert_array_equal(native_settled.reindex(traded.index), traded)
            checks["native_close_checks"] += len(traded)
            opens = loaded_bars(plan, hashes, pair, "5m", "open")
            entry = opens.reindex(days + DELAY).set_axis(days)
            for key, hold in HORIZONS.items():
                exit_ = opens.reindex(days + DELAY + hold).set_axis(days)
                labels[key][pair] = exit_.div(entry).sub(1).where(daily.close.notna())
        for name in FIELDS:
            features[name][pair] = daily[name]
        if position % 50 == 0 or position == len(pairs):
            print(year, position, "of", len(pairs), flush=True)
    raw = {name: pd.DataFrame(rows, index=days) for name, rows in features.items()}
    panels = {}
    for name, hold in HORIZONS.items():
        dates = days[::int(hold / DAY)]
        dates = dates[(dates + DELAY + hold <= last_tradable_clock) & raw["close"].count(axis=1).loc[dates].ge(16)]
        panels[name] = ({field: values.loc[dates] for field, values in raw.items()},
                        pd.DataFrame(labels[name], index=days).reindex(columns=pairs).loc[dates])
    return panels, checks


def payoff(scores, labels):
    paths = {name: [] for name in FACTORS}
    for clock, prices in labels.iterrows():
        selected = {name: prices.reindex(frame.loc[clock].nlargest(4).index)
                    for name, frame in scores.items()}
        if all(len(fills) == 4 and fills.notna().all() for fills in selected.values()):
            for name, fills in selected.items():
                paths[name].extend(fills)
    report = {}
    for cost in (8, 15):
        fee = cost / 10000
        rows = {}
        for name, prices in paths.items():
            net = (1 + np.asarray(prices)) * (1 - fee) / (1 + fee) - 1
            rows[name] = {"n": len(net), "mean": float(net.mean()), "up_5pct": float((net >= .05).mean()),
                          "down_5pct": float((net <= -.05).mean())} if len(net) else {"n": 0}
        report[str(cost)] = rows
    return report


def qualified(native, returns):
    candidate, *controls = FACTORS
    main = native["full"][candidate]
    checks = {
        "all_native_ok": all(row["status"] == "ok" for scores in native.values() for row in scores.values()),
        "pooled_ic": main["ic_mean"] > max(.02, *(native["full"][name]["ic_mean"] for name in controls)),
        "pooled_ir": main["ir"] > .15,
        "positive_both_years": all(native[y][candidate]["ic_mean"] > 0 for y in YEARS),
    }
    for year in YEARS:
        for cost, rows in returns[year].items():
            signal = rows[candidate]
            checks[f"{year}_{cost}bp"] = signal["n"] >= 160 and (
                signal["mean"] > max(0, *(rows[name]["mean"] for name in controls))
                and signal["up_5pct"] > max(rows[name]["up_5pct"] for name in controls)
                and signal["down_5pct"] <= max(rows[name]["down_5pct"] for name in controls)
            )
    return checks


def freeze():
    zoo = HERE / "zoo"
    inputs = {year: (BASE / f"annual_{year}/registrations/original-plan.json",
                     receipt(BASE / f"annual_{year}/intake_progress.json")) for year in YEARS}
    governance = [HERE / "protocol.json", Path(__file__), HERE / "archive_tape.py",
                  AGENT / "src/factors/registry.py",
                  AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/tools/factor_analysis_tool.py",
                  HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
                  HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
                  FT / "research/crypto/nfi80_extended_windows_20261126_v1/annual_inputs.py",
                  *sorted((zoo / "core").glob("*.py"))]
    record = {"source_files": [receipt(path) for path in governance],
              "annual_inputs": {y: [receipt(p), i] for y, (p, i) in inputs.items()},
              "financial_results_observed": False}
    path = HERE / "freeze.json"
    if path.exists():
        assert record == read(path), "Frozen study inputs or implementation changed"
    else:
        write(path, record)
    return inputs


def main():
    inputs = freeze()
    projection = receipt(HERE / "projected/manifest.json")
    volume = read(checked(projection))
    assert checked(volume["frozen_manifest"]) == HERE / "freeze.json"
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    results = {}
    prepared, checks = {}, {}
    for year, (plan, _) in inputs.items():
        prepared[year], checks[year] = yearly_inputs(read(plan), volume["years"][year], year)
    for horizon in HORIZONS:
        periods = {}
        for year in YEARS:
            panel, labels = prepared[year][horizon]
            scores = {name: registry.compute(name, panel) for name in FACTORS}
            assert all(score.notna().equals(panel["close"].notna()) for score in scores.values())
            periods[year] = scores, labels
        periods["full"] = (
            {name: pd.concat([scores[name] for scores, _ in periods.values()]).sort_index(axis=1)
             for name in FACTORS},
            pd.concat([labels for _, labels in periods.values()]).sort_index(axis=1),
        )
        native, tails = {}, {}
        for period, (scores, labels) in periods.items():
            destination = output / horizon / period
            destination.mkdir(parents=True)
            label_path = destination / "labels.csv.gz"
            labels.to_csv(label_path, compression="gzip")
            native[period] = {name: native_review(destination / name, frame, label_path)
                              for name, frame in scores.items()}
            tails[period] = payoff(scores, labels)
        gates = qualified(native, tails)
        results[horizon] = {"native": native, "tails": tails, "checks": gates, "advance": all(gates.values())}
    write(HERE / "result.json", {"checks": checks, "horizons": results, "native_factor_analysis_runs": 18,
                                 "funded_accounts": 0, "orders_enabled": False, "projected_source": projection})
    print({h: item["advance"] for h, item in results.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze-only", action="store_true")
    (freeze if parser.parse_args().freeze_only else main)()
