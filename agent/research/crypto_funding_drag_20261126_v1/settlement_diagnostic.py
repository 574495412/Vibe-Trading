"""Attribute fixed-path funding on the already ranked price observations."""

from collections import defaultdict
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from study import DAY, DELAY, FACTORS, HOUR, PLANS, checked, loaded_bars, read, receipt, symbol_file, write


def one_contract(plan, fingerprints, pair, times):
    mark_key = symbol_file(pair, "1h").replace("-1h-futures", "-1h-mark")
    funding_key = mark_key.replace("-1h-mark", "-1h-funding_rate")
    paths = {key: checked({"path": str(Path(plan["datadir"]) / key), "sha256": fingerprints[key]})
             for key in (mark_key, funding_key)}
    marks = pd.read_feather(paths[mark_key], columns=["date", "open"]).set_index("date").open
    fund = pd.read_feather(paths[funding_key], columns=["date", "funding_rate"]).set_index("date").funding_rate
    assert fund.index.is_monotonic_increasing and fund.index.is_unique
    value = fund * marks.reindex(fund.index)
    buys = loaded_bars(plan, fingerprints, pair, "5m", "open")
    available = {}
    for decision in sorted(times):
        entry, finish = decision + DELAY, decision + DELAY + DAY
        events = value.loc[entry:finish]
        clocks = events.index
        if (not len(events) or not np.isfinite(events).all()
                or max(clocks[0] - entry, finish - clocks[-1]) > 9 * HOUR
                or (clocks[1:] - clocks[:-1] > 9 * HOUR).any()):
            continue
        fill = buys.at[entry]
        assert fill > 0
        available[decision] = -float(events.sum()) / fill
    return available


def collect(year, plan, frozen):
    directory = HERE / "diagnostics"
    matrix = pd.read_csv(directory / f"{year}_labels.csv.gz", index_col=0,
                         parse_dates=True, float_precision="round_trip")
    times = pd.to_datetime(frozen["tails"][year]["paired_clocks"], utc=True)
    selected, by_pair = {}, defaultdict(set)
    for factor in FACTORS:
        score = pd.read_csv(directory / factor / year / "factor.csv.gz", index_col=0,
                            parse_dates=True, float_precision="round_trip")
        chosen = [(time, pair) for time in times for pair in score.loc[time].nlargest(4, keep="first").index]
        selected[factor] = chosen
        for time, pair in chosen:
            by_pair[pair].add(time)
    digest = read(checked(plan["data_receipts"]))
    cash = {pair: one_contract(plan, digest, pair, times) for pair, times in by_pair.items()}
    rows = {name: [] for name in FACTORS}
    for name, picks in selected.items():
        for time, pair in picks:
            if time in cash[pair]:
                rows[name].append((matrix.at[time, pair], cash[pair][time]))
    return rows, {name: len(picks) - len(rows[name]) for name, picks in selected.items()}


def summarize(rows):
    by_cost = {}
    for bps in (15, 8):
        fee = bps / 1e4
        by_cost[str(bps)] = {}
        for name, observed in rows.items():
            raw, carry = np.asarray(observed).T
            price = (1 + raw) * (1 - fee) / (1 + fee) - 1
            carry = carry / (1 + fee)
            net = price + carry
            by_cost[str(bps)][name] = {
                "labels": len(raw), "mean_price_net": float(price.mean()),
                "mean_mark_based_funding": float(carry.mean()), "mean_including_funding": float(net.mean()),
                "up_5pct_with_funding": float((net >= .05).mean()),
                "down_5pct_with_funding": float((net <= -.05).mean()),
            }
    return by_cost


def main():
    source = HERE / "result.json"
    frozen = read(source)
    study = read(HERE / "freeze.json")
    result, samples = {}, {}
    for year, pointer in PLANS.items():
        plan = read(pointer)
        assert study["annual_inputs"][year]["data_receipts"] == plan["data_receipts"]
        samples[year], omissions = collect(year, plan, frozen)
        result[year] = {"outcomes": summarize(samples[year]), "funding_omissions": omissions}
        print(year, "settlement omissions", omissions, flush=True)
    all_samples = {name: [row for selection in samples.values() for row in selection[name]] for name in FACTORS}
    result["full"] = {"outcomes": summarize(all_samples)}
    write(HERE / "settlement_diagnostic.json", {
        "scope": "Supporting fixed-exposure arithmetic after the frozen screen. The qualifying rules are unchanged.",
        "factor_screen": receipt(source), "entry_and_exit": "same 00:05 openings as original label",
        "funding_model": "native normalized settlement rate times open mark at settlement per unit of exposure",
        "periods": result, "new_wallets": 0, "orders_enabled": False,
    })


if __name__ == "__main__":
    main()
