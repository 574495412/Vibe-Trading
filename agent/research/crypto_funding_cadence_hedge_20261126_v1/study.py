"""Test whether a causal BTC hedge adds value to fixed funding events."""

from collections import Counter, defaultdict
from math import fsum, isclose
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import linregress


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_extreme_bar_skew_20261126_v1.study import funded_cash
from crypto_funding_interval_20261126_v1.study import CANDIDATE, HERE as PARENT
from crypto_weekly_high_anchor_20261126_v1.study import COSTS, DAY, DELAY, IndependentShardRead, positive_series
from perp_discount_reversal_20261126_v1.study import FT, checked, read, receipt, summarize_tail, write


BTC = "BTC/USDT:USDT"
STEP = pd.Timedelta(hours=4)
DAYS = 30
YEARS = ("2025", "2026")
MODELS = ("paired", "matched_alt_cash", "full_alt")


def completed_closes(reader, pair):
    values = positive_series(reader(pair, "4h-futures"), "close", positive_volume=True)
    assert values.index.equals(values.index.floor("4h"))
    return values.shift(freq=STEP)


def fit_beta(pair_closes, btc_closes, clock):
    cutoff = clock.normalize()
    grid = pd.date_range(cutoff - DAYS * DAY, cutoff, freq=STEP).as_unit("ns")
    assert cutoff < clock and len(grid) == 181
    panel = pd.concat([btc_closes.reindex(grid), pair_closes.reindex(grid)], axis=1)
    if panel.isna().any().any():
        return None
    x, y = np.diff(np.log(panel.to_numpy()), axis=0).T
    variance = float(np.var(x))
    if not variance > 0:
        return None
    beta = float(np.mean((x - x.mean()) * (y - y.mean())) / variance)
    independent = linregress(x, y).slope
    assert isclose(beta, independent, rel_tol=1e-12, abs_tol=1e-12)
    return beta if np.isfinite(beta) and beta > 0 else None


def event_inputs(source, frozen_parent):
    parent = read(checked(frozen_parent))
    phase = parent["sections"]["pooled"]
    root = PARENT / "diagnostics" / "pooled"
    alt_prices = pd.read_csv(root / "gross/labels.csv.gz", index_col=0, parse_dates=True, float_precision="round_trip")
    funding = pd.read_csv(root / "funding.csv.gz", index_col=0, parse_dates=True, float_precision="round_trip")
    assert alt_prices.index.equals(funding.index) and alt_prices.columns.equals(funding.columns)
    times = pd.DatetimeIndex([row["clock"] for row in phase["matched"]["long"]]).as_unit("ns")
    reader = IndependentShardRead(source)
    cash, checks = funded_cash(reader(BTC, "1h-funding_rate"),
                               positive_series(reader(BTC, "1h-mark"), "open"), times)
    btc = positive_series(reader(BTC, "5m-futures"), "open", positive_volume=True)
    start_price = btc.reindex(times + DELAY).set_axis(times)
    end_price = btc.reindex(times + DAY + DELAY).set_axis(times)
    btc_price_return = end_price.div(start_price).sub(1)
    btc_funding = cash.div(start_price)
    btc_closes = completed_closes(reader, BTC)
    close_cache = {}
    observations, gaps = [], []
    for record, clock in zip(phase["matched"]["long"], times, strict=True):
        for pair in record["selections"][CANDIDATE]:
            if pair == BTC:
                gaps.append({"clock": clock.isoformat(), "pair": pair, "reason": "same_symbol"})
                continue
            if pair not in close_cache:
                close_cache[pair] = completed_closes(reader, pair)
            beta = fit_beta(close_cache[pair], btc_closes, clock)
            numbers = (alt_prices.at[clock, pair], funding.at[clock, pair], btc_price_return.at[clock], btc_funding.at[clock])
            if beta is None or not all(np.isfinite(value) for value in numbers):
                gaps.append({"clock": clock.isoformat(), "pair": pair,
                             "reason": "beta_history" if beta is None else "hedge_execution_tape"})
                continue
            a, af, b, bf = map(float, numbers)
            observations.append({"clock": clock.isoformat(), "pair": pair, "beta": beta,
                                 "alt_price_return": a, "alt_funding_paid": af, "btc_price_return": b, "btc_funding_paid": bf})
    expected = phase["economics"]["15"]["long"][CANDIDATE]["labels"]
    assert expected == len(observations) + len(gaps)
    return observations, {"excluded": gaps, "original_opportunities": expected, "original_active_days": len(times),
                          "funding_sum_checks": checks, "source_reads": dict(reader.calls)}


def daily_opportunities(observations, cost):
    grouped = defaultdict(list)
    fee = cost / 10_000
    for row in observations:
        a, af, b, bf = (row[key] for key in ("alt_price_return", "alt_funding_paid", "btc_price_return", "btc_funding_paid"))
        alt = (a - af - fee * (2 + a)) / (1 + fee)
        short = (-b + bf - fee * (2 + b)) / (1 + fee)
        long_weight = 1 / (1 + row["beta"])
        short_weight = 1 - long_weight
        assert isclose(short_weight, long_weight * row["beta"], rel_tol=1e-12, abs_tol=1e-12)
        full = {"paired": alt * long_weight + short * short_weight, "matched_alt_cash": alt * long_weight, "full_alt": alt,
                "short_leg_net": short * short_weight, "short_budget_fraction": short_weight}
        grouped[row["clock"]].append(full)
    days = {}
    for clock, rows in grouped.items():
        days[clock] = {"opportunities": len(rows), **{field: fsum(row[field] for row in rows) / len(rows) for field in rows[0]}}
    return days


def metrics(days):
    output = {}
    for model in MODELS:
        values = [row[model] for row in days.values()]
        if len(values):
            output[model] = {"mean": fsum(values) / len(values), **summarize_tail(values)}
    return output


def test_admission(by_cost):
    checks = {}
    for cost, result in by_cost.items():
        for year in YEARS:
            period = result["yearly"][year]
            enough = period["clocks"] >= 10
            checks[f"{year}_{cost}bp_support"] = enough
            scores = period["metrics"]
            checks[f"{year}_{cost}bp_mean"] = enough and scores["paired"]["mean"] > max(0, scores["matched_alt_cash"]["mean"])
        pooled = result["pooled"]
        if pooled:
            hedge, cash, full = (pooled[name] for name in MODELS)
            checks[f"pooled_{cost}bp_tails"] = (hedge["up_5pct"] >= cash["up_5pct"]
                                                and hedge["down_5pct"] <= cash["down_5pct"]
                                                and hedge["down_5pct"] < full["down_5pct"])
        else:
            checks[f"pooled_{cost}bp_tails"] = False
    return {"advance": all(checks.values()), "checks": checks}


def main():
    parent = receipt(PARENT / "result.json")
    validation = receipt(PARENT / "verification.json")
    assert read(checked(validation))["result"] == parent
    original = read(checked(parent))
    assert not original["admission"]["long"]["advance"]
    market = read(checked(original["frozen"]))["manifest"]
    files = [HERE / "protocol.json", Path(__file__), PARENT / "study.py",
             PARENT / "diagnostics/pooled/gross/labels.csv.gz", PARENT / "diagnostics/pooled/funding.csv.gz",
             HERE.parent / "crypto_extreme_bar_skew_20261126_v1/study.py",
             HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py"]
    frozen = {"parent_result": parent, "parent_verification": validation, "market_manifest": market,
              "files": [receipt(path) for path in files], "hedged_economics_observed_at_freeze": False}
    path = HERE / "freeze.json"
    if path.exists():
        assert read(path) == frozen
    else:
        write(path, frozen)
    observations, evidence = event_inputs(market, parent)
    by_cost = {}
    for cost in COSTS:
        days = daily_opportunities(observations, cost)
        counts = Counter(pd.Timestamp(clock).year for clock in days)
        periods = {}
        for year in YEARS:
            subset = {clock: row for clock, row in days.items() if clock[:4] == year}
            periods[year] = {"clocks": counts[int(year)], "metrics": metrics(subset)}
        by_cost[str(cost)] = {"daily_endpoints": days, "yearly": periods, "pooled": metrics(days)}
    verdict = test_admission(by_cost)
    write(HERE / "result.json", {"freeze": receipt(path), "coverage": evidence, "observations": observations,
                                 "by_cost_bp": by_cost, "admission": verdict, "new_native_accounts": 0,
                                 "orders_enabled": False})
    print(len(observations), verdict, flush=True)


if __name__ == "__main__":
    main()
