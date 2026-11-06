"""Independent target/account arithmetic over native evidence, never a simulator."""

import argparse
from collections import defaultdict, deque
import json
import math
from pathlib import Path
import statistics
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from capture_sources import HERE, ROOT, sha, save


def read(p):
    return json.loads(Path(p).read_text())


def expected_targets(candidate, inputs, calendar):
    mode = candidate["mode"]
    result = {}
    if mode == "FIXED":
        return {s: pd.Series(candidate["weights"][s], index=f.index) for s, f in inputs.items()}
    if mode == "FABER":
        for s, f in inputs.items():
            months = deque(maxlen=10)
            state = 0.0
            values = []
            for day, row in f.iterrows():
                nextday = calendar[calendar.get_loc(day) + 1]
                if nextday.month != day.month:
                    months.append(float(row.total_return))
                    if len(months) == 10:
                        mean = sum(months) / 10
                        if months[-1] > mean:
                            state = 1.0
                        elif months[-1] < mean:
                            state = 0.0
                values.append(state)
            result[s] = pd.Series(values, index=f.index)
        return result
    if mode == "TURN":
        for s, f in inputs.items():
            values = []
            for day in f.index:
                nxt = calendar[calendar.get_loc(day) + 1]
                later = calendar[calendar.get_loc(nxt) + 1]
                monthdays = calendar[(calendar.year == nxt.year) & (calendar.month == nxt.month)]
                values.append(float(later.month != nxt.month or nxt in monthdays[:3]))
            result[s] = pd.Series(values, index=f.index)
        return result
    symbols = sorted(inputs)
    idx = inputs[symbols[0]].index
    values = {s: [] for s in symbols}
    state = {s: 0.0 for s in symbols}
    for i, day in enumerate(idx):
        nextday = calendar[calendar.get_loc(day) + 1]
        end = nextday.month != day.month
        if mode == "PAIRED" and end and nextday.month in [3, 6, 9, 12]:
            score = {}
            for s, f in inputs.items():
                available = [d for d in f.index[: i + 1] if (day - d).days <= 90]
                last = float(f.loc[day, "total_return"])
                first = float(f.loc[available[0], "total_return"])
                score[s] = 1 - first / last
            chosen = sorted(symbols, key=lambda s: (-score[s], inputs[s].selection_role.iloc[0]))[0]
            state = {s: float(s == chosen) for s in symbols}
        elif mode == "INCUMBENT" and end and i >= 252:
            score = {}
            for s, f in inputs.items():
                xs = f.total_return.iloc[i - 252 : i + 1].tolist()
                returns = [b / a - 1 for a, b in zip(xs, xs[1:])]
                score[s] = (xs[-22] / xs[0] - 1) / statistics.stdev(returns[-63:])
            selected = sorted(symbols, key=lambda s: (-score[s], s))[:3]
            state = {s: 0.8 / 3 if s in selected else 0.0 for s in symbols}
        for s in symbols:
            values[s].append(state[s])
    return {s: pd.Series(v, index=idx) for s, v in values.items()}


def verify_account(row, prepared):
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    protocol = read(provenance["protocol_path"])
    contract = protocol["markets"][row["market"]]
    receipt = read(run / "backtest_tool_receipt.json")
    bench = read(run / "bench_readback.json")
    for file, key in [
        (run / "config.json", "config_sha256"),
        (run / "code/signal_engine.py", "signal_sha256"),
        (run / "data_bridge.yaml", "bridge_sha256"),
    ]:
        assert sha(file) == provenance[key], file
    assert sha(provenance["protocol_path"]) == provenance["protocol_sha256"]
    assert sha(HERE / "prepared.json") == provenance["prepared_sha256"]
    for file, digest in provenance["source_sha256"].items():
        assert sha(ROOT / file) == digest, file
    for file, digest in provenance["inputs"].items():
        assert sha(file) == digest, file
    if row["status"] != "ok":
        assert not bench and receipt["bench_record"]["status"] == "skipped"
        assert not (run / "artifacts/metrics.csv").exists()
        errors = [
            line
            for line in (receipt.get("stderr", "") + "\n" + receipt.get("stdout", "")).splitlines()
            if line.startswith(("ValueError:", "RuntimeError:"))
        ]
        return {
            **row,
            "complete": False,
            "reason": errors[-1] if errors else "inspect native failure receipt",
            "economically_eligible": False,
        }
    assert len(bench) == 1 and row["bench"]["status"] == "recorded"
    assert (bench[0]["test_start"], bench[0]["test_end"]) == (contract["start"], contract["end"])
    inputs = {s: pd.read_csv(run / "input" / f"{s}.csv", index_col=0, parse_dates=True) for s in config["codes"]}
    calendar = xcals.get_calendar(
        "XNYS" if row["market"] == "US" else "XHKG", start="2013-01-01", end="2027-02-01"
    ).schedule.index
    expected = expected_targets(provenance["candidate"], inputs, calendar)
    out = run / "artifacts"
    targets = pd.read_csv(out / "target_positions.csv", index_col=0, parse_dates=True)
    eq = pd.read_csv(out / "equity.csv", index_col=0, parse_dates=True)
    metrics = pd.read_csv(out / "metrics.csv").iloc[0].to_dict()
    assert eq.index.equals(calendar[(calendar >= contract["start"]) & (calendar <= contract["end"])])
    target_error = max(
        float((expected[s].shift(1).reindex(targets.index).fillna(0) - targets[s]).abs().max()) for s in targets
    )
    assert target_error < 1e-10, (row["key"], "target mismatch", target_error)
    fills = [json.loads(line) for line in (out / "fills.jsonl").read_text().splitlines()]
    by_day = defaultdict(list)
    for fill in fills:
        by_day[fill["timestamp"][:10]].append(fill)
    prefix = row["market"].lower()
    events = defaultdict(list)
    for event in config[prefix + "_corporate_actions"]:
        events[event["date"]].append(event)
    journal = read(out / "corporate_action_journal.json")
    actual_actions = defaultdict(list)
    for event in journal:
        actual_actions[event["processed_session"]].append(event)
    cash_journal = {r["date"]: r for r in read(out / "cash_account_journal.json")}
    cash = float(contract["initial_cash"])
    initial = cash
    held = {s: 0.0 for s in inputs}
    claims = []
    fees = slippage = turnover = entitlements = 0.0
    nav_errors = []
    cash_errors = []
    gross = []
    spendable = []
    capacity = []
    target_bounds = 0
    settlement = pd.to_datetime(config[prefix + "_settlement_dates"])
    mask = set(config["rebalance_mask"])
    c = contract["costs"][row["cost"]]

    def due(day):
        lag = 2 if prefix == "hk" else 3 if day < "2017-09-05" else 2 if day < "2024-05-28" else 1
        return str(settlement[settlement > pd.Timestamp(day)][lag - 1].date())

    def unavailable(day):
        return sum(a["amount"] for a in claims if a["date"] is None or day <= a["date"])

    for ts, nav in eq.iterrows():
        day = str(ts.date())
        expected_action_count = 0
        for event in events[day]:
            s = event["symbol"]
            q = held[s]
            if q == 0:
                continue
            assert event["kind"] == "dividend"
            actual = [a for a in actual_actions[day] if a["symbol"] == s and a["kind"] == "dividend"]
            assert len(actual) == 1 and abs(actual[0]["held_size"] - q) < 1e-8
            value = q * float(event["amount"])
            entitlements += value
            if event.get("pay_date") is None and row["claim"] == "zero":
                value = 0.0
            cash += value
            claims.append({"date": event.get("pay_date"), "amount": value, "symbol": s, "kind": "dividend"})
            expected_action_count += 1
        assert len(actual_actions[day]) == expected_action_count
        nav_open = cash + sum(q * float(inputs[s].loc[ts, "open"]) for s, q in held.items())
        opening_held = held.copy()
        used = defaultdict(float)
        # Daily cash journal is before forced terminal close. Independently
        # check that snapshot before applying the first terminal fill.
        checked_journal = False

        def check_cash():
            j = cash_journal[day]
            cash_errors.extend(
                [abs(cash - j["capital_including_claims"]), abs(cash - unavailable(day) - j["available_cash"])]
            )

        for f in by_day[day]:
            s = f["symbol"]
            q = float(f["signed_quantity"])
            terminal = f["reason"] == "end_of_backtest"
            if terminal and not checked_journal:
                check_cash()
                checked_journal = True
            assert terminal or day in mask, (day, "unscheduled fill")
            lot = config["hk_lot_sizes"][s] if prefix == "hk" else 1
            assert abs(q / lot - round(q / lot)) < 1e-8, (s, "invalid fill lot")
            raw = float(inputs[s].loc[ts, "close" if terminal else "open"])
            price = raw * (1 + math.copysign(c["slippage_bps"] / 10000, q))
            assert abs(price - f["execution_price"]) < 1e-7
            value = q * price
            fee = max(abs(value) * c["fee_bps"] / 10000, c["minimum_fee"])
            assert abs(fee - f["fee"]) < 1e-7 and abs(abs(value) - f["notional"]) < 1e-6
            prior = inputs[s].index[inputs[s].index.get_loc(ts) - 1]
            limit = float(inputs[s].loc[prior, "volume"]) * 0.001
            used[s] += abs(q)
            capacity.append(used[s] / limit)
            assert inputs[s].loc[ts, "volume"] > 0 and used[s] <= limit + 1e-8
            if not terminal:
                weight = float(targets.loc[ts, s])
                desired = math.floor(nav_open * weight / price / lot) * lot
                if q > 0:
                    assert q <= max(0, desired - opening_held[s]) + 1e-8
                else:
                    assert abs(-q - (opening_held[s] - desired)) < 1e-8
                target_bounds += 1
            if q > 0:
                assert cash - unavailable(day) + 1e-6 >= value + fee, (row["key"], day, "unsettled buying power spent")
            else:
                claims.append({"date": due(day), "amount": -value - fee, "symbol": s, "kind": "sale"})
            cash -= value + fee
            held[s] += q
            assert held[s] >= -1e-8
            fees += fee
            slippage += abs(q) * abs(price - raw)
            turnover += abs(value)
        if not checked_journal:
            check_cash()
        marked = sum(q * float(inputs[s].loc[ts, "close"]) for s, q in held.items())
        value = cash + marked
        nav_errors.append(abs(value - float(nav.equity)))
        gross.append(marked / value)
        spendable.append((cash - unavailable(day)) / value)
    assert max(nav_errors) < 1e-5 and max(cash_errors) < 1e-5, (row["key"], max(nav_errors), max(cash_errors))
    assert all(abs(q) < 1e-8 for q in held.values())
    native_claims = read(out / "cash_receivables.json")

    def claim_totals(items):
        result = defaultdict(float)
        for a in items:
            result[(a["date"], a["symbol"], a["kind"])] += a["amount"]
        return result

    left, right = claim_totals(claims), claim_totals(native_claims)
    assert left.keys() == right.keys() and max([abs(left[k] - right[k]) for k in left] or [0]) < 1e-5
    values = np.r_[initial, eq.equity.to_numpy()]
    rets = values[1:] / values[:-1] - 1
    dd = float(np.min(values / np.maximum.accumulate(values) - 1))
    total = float(values[-1] / initial - 1)
    sharpe = float(np.mean(rets) / (np.std(rets, ddof=1) + 1e-10) * np.sqrt(252))
    annual = float((1 + total) ** (252 / len(eq)) - 1)
    for k, v in [("total_return", total), ("max_drawdown", dd), ("sharpe", sharpe), ("annual_return", annual)]:
        assert abs(float(metrics[k]) - v) < 2e-6, (row["key"], k, metrics[k], v)
        if k in bench[0]:
            assert abs(float(bench[0][k]) - v) < 2e-6
    cagr = (values[-1] / initial) ** (365.2425 / ((eq.index[-1] - eq.index[0]).days + 1)) - 1
    segments = {}
    for start, end in protocol["gates"]["subperiods"][row["market"]]:
        before = eq.loc[eq.index < pd.Timestamp(start)]
        seed = float(before.equity.iloc[-1]) if len(before) else initial
        segment = eq.loc[start:end]
        segments[start + ".." + end] = float(segment.equity.iloc[-1] / seed - 1)
    years = {}
    seed = initial
    for year, group in eq.groupby(eq.index.year):
        years[str(year)] = float(group.equity.iloc[-1] / seed - 1)
        seed = float(group.equity.iloc[-1])
    return {
        **row,
        "complete": True,
        "final_nav": float(values[-1]),
        "net_cagr": float(cagr),
        "total_return": total,
        "max_drawdown": dd,
        "sharpe": sharpe,
        "native_annual_return": annual,
        "fees": fees,
        "slippage": slippage,
        "turnover_initial_capital": turnover / initial,
        "average_gross": float(np.mean(gross)),
        "average_spendable_cash_fraction": float(np.mean(spendable)),
        "cash_drag_measure": "Uninvested exposure and spendable-cash fraction; no counterfactual financing/yield profit is invented.",
        "dividend_entitlements": entitlements,
        "end_unavailable_claims": unavailable(str(eq.index[-1].date())),
        "end_dividend_receivables": sum(
            a["amount"]
            for a in claims
            if a["kind"] == "dividend" and (a["date"] is None or str(eq.index[-1].date()) <= a["date"])
        ),
        "calendar_years": years,
        "segments": segments,
        "fill_count": len(fills),
        "equity_rows": len(eq),
        "target_cells_checked": targets.size,
        "fill_target_bounds_checked": target_bounds,
        "max_target_error": target_error,
        "max_nav_error": max(nav_errors),
        "max_cash_error": max(cash_errors),
        "max_capacity_utilization": max(capacity, default=0),
        "independent_oos": False,
        "deployment_eligible": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    rows = read(HERE / "runtime" / args.batch / "accounts.json")
    prepared = read(HERE / "prepared.json")
    results = []
    for row in rows:
        checked = verify_account(row, prepared)
        results.append(checked)
        save(
            HERE / f"verification_{args.batch}.json",
            {"accounts": results, "verification_in_progress": len(results) != len(rows)},
        )
        print(
            json.dumps(
                {
                    "key": row["key"],
                    "complete": checked["complete"],
                    "target_cells": checked.get("target_cells_checked"),
                    "max_nav_error": checked.get("max_nav_error"),
                }
            ),
            flush=True,
        )
    audit = read(HERE / "source_audit.json")
    for record in audit["protected_files"]:
        assert sha(record["path"]) == record["sha256"]
    for record in audit["protected_services"]:
        assert sha(record["release_path"]) == record["release_sha256"]
    save(
        HERE / "verification_summary.json",
        {
            "accounts": len(results),
            "complete": sum(r["complete"] for r in results),
            "failed_native_runs": sum(not r["complete"] for r in results),
            "all_successful_accounts_reconciled": True,
            "equity_rows": sum(r.get("equity_rows", 0) for r in results),
            "fills": sum(r.get("fill_count", 0) for r in results),
            "target_cells": sum(r.get("target_cells_checked", 0) for r in results),
            "paper_releases_and_sources_unchanged": True,
            "independent_oos": False,
            "deployment_authorized": False,
        },
    )


if __name__ == "__main__":
    main()
