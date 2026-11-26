"""Screen fixed alternative rankings on contemporaneous NFI entry outcomes."""

from math import fsum
from pathlib import Path
from statistics import fmean
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_market_salience_20261126_v1 import study as salience
from crypto_weekly_high_anchor_20261126_v1.study import (
    DAY, DELAY, GATE, IndependentShardRead, native_checks, positive_series,
)
from nfi_entry_payoff_20261126_v1.study import AUDITOR, stats_from
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, native_review, read, receipt, write


REFERENCE = FT / "research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_trade_attribution.json"
SALIENCE = "market_salience"
REVERSAL = "price_reversal"
TURNOVER = "quote_turnover"
RANKS = (SALIENCE, REVERSAL, TURNOVER)
PERIODS = ("2025", "2026_to_nov09")


def freeze_accounts():
    source = receipt(REFERENCE)
    records = read(checked(source))["comparisons"]
    wallets = {}
    for cost, periods in records.items():
        for name, row in periods.items():
            pair = {}
            assert abs(row["reconciliation_error_usdt"]) < 1e-6
            for role in ("12", "14"):
                refs = row["native_receipts"][role]
                base = checked(refs[".zip"]).parents[1]
                plan = receipt(base / "registered_plan.json")
                outcome = receipt(base / "result.json")
                assert read(checked(outcome))["cost_bps_per_side"] == int(cost)
                pair[role] = {"native": refs[".zip"], "nav": refs[".parquet"], "plan": plan, "result": outcome,
                              "approvals": receipt(base / "initial_entry_checks.json")}
            wallets[f"{name}_{cost}bp"] = pair
    return source, wallets


def daily_scores(manifest_ref):
    market = read(checked(manifest_ref))
    schedule = read(checked(market["schedule"]))
    reader = IndependentShardRead(manifest_ref)
    start = salience.START - 8 * DAY
    stop = pd.Timestamp(market["stop_exclusive"]) - DAY
    grid = pd.date_range(start, stop, freq="D").as_unit("ns")
    members = [schedule["days"][t.date().isoformat()] for t in grid]
    assert all(pd.Timestamp(row["latest_input_close"]) < t and len(set(row["pairs"])) == 80
               for t, row in zip(grid, members, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in members], index=grid).sort_index(axis=1).eq(True)
    closes = pd.DataFrame({pair: positive_series(reader(pair, "1d-futures"), "close", positive_volume=True)
                           .shift(freq=DAY).reindex(grid) for pair in active}, index=grid)
    traded = closes.pct_change(fill_method=None).where(active.shift(1, fill_value=False))
    reference = traded.mean(axis=1).where(traded.count(axis=1).ge(60))
    assets = closes.drop(columns=salience.BTC)
    panel = {"close": assets, "market_return": pd.DataFrame({p: reference for p in assets}, index=grid)}
    registry = Registry(zoo_root=Path(salience.__file__).resolve().parent / "zoo")
    assert not registry.health()["failed"]
    names = {SALIENCE: salience.ALPHA, REVERSAL: salience.CONTROL[1]}
    scores = {key: registry.compute(factor, panel) for key, factor in names.items()}
    split = grid[len(grid) // 2]
    for key, factor in names.items():
        expected = registry.compute(factor, {field: series.loc[:split] for field, series in panel.items()})
        pd.testing.assert_frame_equal(expected, scores[key].loc[:split], check_exact=True)
    return scores, {"causal_prefix_reproductions": len(names), "independent_source_reads": dict(reader.calls)}


def first_entries(raw):
    by_clock = {}
    for campaign in raw["trades"]:
        order = next(item for item in campaign["orders"] if item["ft_is_entry"])
        clock = pd.Timestamp(order["order_filled_timestamp"], unit="ms", tz="UTC")
        events = by_clock.setdefault(clock, {})
        assert campaign["pair"] not in events
        events[campaign["pair"]] = campaign
    return by_clock


def compare_case(wallets, scores):
    reference = {name: stats_from(checked(row["native"])) for name, row in wallets.items()}
    fills = {name: first_entries(book) for name, book in reference.items()}
    setup = read(checked(wallets["14"]["plan"]))
    original = read(checked(wallets["12"]["plan"]))
    assert setup["historical_schedule"] == original["historical_schedule"]
    schedule = read(checked(setup["historical_schedule"]))
    approvals = {(pd.Timestamp(r["time"]), r["pair"]) for r in read(checked(wallets["14"]["approvals"]))
                 if r["accepted"] and r["inside_current_pool"]}
    nav = pd.read_parquet(checked(wallets["14"]["nav"]), columns=["date", "marked_equity"]).set_index("date").marked_equity
    occupied = pd.read_parquet(checked(wallets["12"]["nav"]), columns=["date", "open_trades"]).set_index("date").open_trades
    assert nav.index.equals(occupied.index) and nav.iloc[0] == original["initial_equity_usdt"] == 1000
    excluded, by_clock, pressure = {}, {}, {}
    for clock, entries in sorted(fills["14"].items()):
        if len(entries) < 2:
            continue
        previous = nav.get(clock - DELAY)
        day = (clock - DELAY).normalize()
        listed = schedule["days"][clock.date().isoformat()]
        assert pd.Timestamp(listed["latest_input_close"]) < clock
        rank = {pair: pos for pos, pair in enumerate(listed["pairs"], start=1)}
        flags = set()
        if previous is None or not np.isfinite(previous) or previous <= 0:
            flags.add("no_prior_mark")
        choices = {}
        for pair, campaign in entries.items():
            if campaign["exit_reason"] == "force_exit":
                flags.add("unfinished_natural_close")
            if (clock, pair) not in approvals or campaign["open_timestamp"] != clock.value // 1_000_000:
                flags.add("unmatched_approval")
            side = -1 if campaign["is_short"] else 1
            values = {key: frame.at[day, pair] * side if day in frame.index and pair in frame.columns else np.nan
                      for key, frame in scores.items()}
            if pair not in rank or not np.isfinite(list(values.values())).all():
                flags.add("missing_score_or_schedule")
                continue
            if previous is not None and previous > 0:
                choices[pair] = {**values, TURNOVER: -rank[pair], "payoff": campaign["profit_abs"] / float(previous),
                                 "net_usdt": campaign["profit_abs"], "prior_equity": float(previous), "side": side}
        if flags:
            excluded[clock.isoformat()] = sorted(flags)
            continue
        assert len(choices) == len(entries)
        by_clock[clock] = choices
        older = fills["12"].get(clock, {})
        if occupied.get(clock + DELAY) == 12 and older and older.keys() < entries.keys():
            assert all(older[pair]["is_short"] == entries[pair]["is_short"] for pair in older)
            pressure[clock] = sorted(older)
    return by_clock, pressure, excluded


def evaluate(root, by_clock, pressure):
    root.mkdir()
    labels = pd.DataFrame({date: {pair: r["payoff"] for pair, r in rows.items()}
                           for date, rows in by_clock.items()}).T.sort_index(axis=1)
    label_csv = root / "native_payoffs.csv.gz"
    labels.to_csv(label_csv, compression="gzip")
    supported = sum(len(rows) >= 5 for rows in by_clock.values())
    native, matches, capacity = {}, {}, {}
    for role in RANKS:
        rankings = {date: sorted(rows, key=lambda pair: (-rows[pair][role], pair)) for date, rows in by_clock.items()}
        top = {date: ranking[0] for date, ranking in rankings.items()}
        selected = [by_clock[t][pair]["payoff"] for t, pair in top.items()]
        matches[role] = {"mean_observed_payoff": fmean(selected) if selected else None,
                         "positive_tail_count": sum(x >= .01 for x in selected),
                         "negative_tail_count": sum(x <= -.01 for x in selected),
                         "top_by_clock": {date.isoformat(): pair for date, pair in top.items()}}
        capacity[role] = {}
        for clock, names in pressure.items():
            choices = rankings[clock][:len(names)]
            picked = [by_clock[clock][pair]["payoff"] for pair in choices]
            actual = [by_clock[clock][pair]["payoff"] for pair in names]
            capacity[role][clock.isoformat()] = {"chosen": choices, "observed_front_of_queue": names,
                                                 "normalized_outcome_difference": fsum(picked) - fsum(actual)}
        if supported:
            values = pd.DataFrame({date: {pair: r[role] for pair, r in rows.items()}
                                   for date, rows in by_clock.items()}).T.reindex_like(labels)
            path = root / role
            result = native_review(path, values, label_csv)
            assert native_checks(path, label_csv, result) == supported
            native[role] = result
    tape = {clock.isoformat(): rows for clock, rows in by_clock.items()}
    write(root / "observed_cohorts.json", tape)
    return {"matched_clocks": len(by_clock), "native_rank_ic_clocks": supported, "native": native,
            "top_trade": matches, "capacity_clocks": len(pressure), "same_count_capacity_diagnostic": capacity}


def admission(results):
    gates = {}
    for name, case in results.items():
        if not any(name.startswith(period + "_") for period in PERIODS):
            continue
        ranks = case["top_trade"]
        a, b, c = (ranks[role] for role in RANKS)
        enough = case["matched_clocks"] >= 20
        gates[name] = {"support": enough,
                       "mean": enough and a["mean_observed_payoff"] > max(b["mean_observed_payoff"], c["mean_observed_payoff"]),
                       "positive_tail": enough and a["positive_tail_count"] > max(b["positive_tail_count"], c["positive_tail_count"]),
                       "negative_tail": enough and a["negative_tail_count"] <= min(b["negative_tail_count"], c["negative_tail_count"])}
    assert len(gates) == 4
    return {"by_window_and_cost": gates, "advance": all(all(case.values()) for case in gates.values())}


def main():
    archive, cases = freeze_accounts()
    source_gate = receipt(GATE)
    inherited = read(checked(source_gate))
    assert inherited["checked_full_native_runner_and_sources"]
    source = Path(salience.__file__).resolve().parent
    previous = read(source / "result.json")
    frozen_prior = read(checked(previous["freeze"]))
    for item in frozen_prior["files"]:
        checked(item)
    frozen = HERE / "freeze.json"
    record = {"attribution": archive, "prior_source_study": previous["freeze"], "native_accounts": cases,
              "market_gate": source_gate, "files": [receipt(p) for p in (HERE / "protocol.json", Path(__file__), AUDITOR,
                      AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
                      AGENT / "src/tools/factor_analysis_tool.py")],
              "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
              "crowding_economics_observed_at_freeze": False}
    if frozen.exists():
        assert read(frozen) == record
    else:
        write(frozen, record)
    scores, coverage = daily_scores(inherited["manifest"])
    root = HERE / "diagnostics"
    root.mkdir()
    results = {}
    for name, paths in cases.items():
        observations, pressure, excluded = compare_case(paths, scores)
        results[name] = {**evaluate(root / name, observations, pressure), "excluded_clocks": excluded}
        print(name, len(observations), len(pressure), flush=True)
    gate = admission(results)
    write(HERE / "result.json", {"freeze": receipt(frozen), "data": coverage, "cases": results,
                                 "decision": gate, "funded_accounts": 0, "orders_enabled": False})
    print(gate, flush=True)


if __name__ == "__main__":
    main()
