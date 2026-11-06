"""Frozen, offline ETF experiments. No credentials, broker or network required.

The ledger is an explicit adaptation of the previously sealed ETF account.py:
initial capital is parameterized and upstream EMA orders are state dependent.
This is not a run of the LEAN engine or a reproduction of its original P&L.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib
import json
import math
import platform
import sys
from datetime import datetime, timezone
from decimal import Decimal, localcontext, ROUND_FLOOR
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "factor_etf_combinations_20261105_v1"
old = importlib.import_module("agent.research.factor_etf_combinations_20261105_v1.run")
old_account = importlib.import_module("agent.research.factor_etf_combinations_20261105_v1.account")
D = lambda x: Decimal(str(x))
NAMES = ["lean_ema15_30", "MTUM_vol15_63", "SPY_monthly", "QQQ_monthly",
         "QUAL_monthly", "MTUM_monthly", "quality_momentum", "cash"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text())


def save(p, value):
    with Path(p).open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)


def freeze():
    """Must run before economics; exclusive creation prevents silent amendments."""
    paths = [OLD / "data.json", OLD / "data_admission_v2.json", OLD / "account.py", OLD / "run.py",
             HERE / "upstream/MovingAverageCrossAlgorithm.py", HERE / "upstream/ExponentialMovingAverage.cs",
             HERE / "upstream/LEAN_LICENSE"]
    protocol = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "economic_results_computed": False, "upstream_commit": "d1c09284c438b70eb965b7dc40f44e7dca69e7b5",
        "inputs": {str(p.relative_to(ROOT)): sha(p) for p in paths},
        "candidates": NAMES[:2], "controls": NAMES[2:], "capital_usd": [10000, 100000],
        "costs": {"standard": {"fee_bps": 30, "minimum_fee": 1, "slippage_bps": 10},
                  "stress": {"fee_bps": 60, "minimum_fee": 2, "slippage_bps": 20}},
        "account_count": 32, "start": "2015-01-02", "end": "2026-09-30",
        "seen_history": True, "independent_oos_verified": False,
        "blocks": [["development", "2015-01-02", "2018-12-31"],
                   ["validation", "2019-01-01", "2022-12-31"],
                   ["historical_holdout_already_seen", "2023-01-01", "2026-09-30"]],
        "ema": {"fast": 15, "slow": 30, "smoothing": "2/(period+1)", "seed": "first N observations SMA; zero before N",
                "observations_begin": "2015-01-02", "warmup_before_start": False,
                "entry": "holdings == 0 and fast > slow * 1.00015", "exit": "holdings > 0 and fast < slow",
                "rebalance_while_invested": False, "decision": "after completed daily close; next session open",
                "signal_price": "frozen unadjusted close; dividend cash is independently in ledger"},
        "risk_ablation": {"name": "MTUM_vol15_63", "control": "MTUM_monthly", "target_annual_volatility": .15,
                          "window_returns": 63, "window_closes": 64, "return_type": "simple raw close-to-close",
                          "ddof": 1, "annualization": 252, "target": "min(1, .15 / realized_volatility)",
                          "zero_volatility_weight": 1, "missing_data": "fail; no imputation",
                          "formation": "2014-12-31 then actual NYSE month end using only prices through that close",
                          "risk_remaining": "equity beta, momentum reversals, correlation and gap risk; no loss cap"},
        "execution": {"integer_shares": True, "leverage": 1, "cash_interest": 0, "dividend_withholding_model": .30,
                      "quantity": "floor(prior-close target weight * prior-close NAV / prior-close price)",
                      "volume_cap": "0.1% prior session volume; current zero volume forbids fills",
                      "settlement": "T+3 before 2017-09-05; T+2 before 2024-05-28; T+1 thereafter, bank holiday aware",
                      "cash_available": "settlement/payment close, usable following open", "day_orders": "unfilled quantity expires",
                      "fx": "USD-funded model; no FX borrowing or conversion assumed", "capital_gains_tax": "not modeled for any account"},
        "admission": "positive net CAGR excess versus same-account SPY and max close drawdown <= .35 in both costs; positive historical holdout excess; execution parity separately required",
        "reproduction_scope": "original EMA arithmetic and entry/exit rule verified against vendored source; local raw-close/day-close decision/next-open cash-account adaptation",
        "not_reproduced": ["LEAN engine", "original minute scheduling and adjusted normalization", "2009-2015 author window", "author return claim", "broker execution", "future profit"],
        "search_budget": "one upstream baseline plus one fixed risk ablation; no tuning or alternative windows",
        "orders_enabled": False,
    }
    save(HERE / "baseline_protocol.json", protocol)
    return protocol


def ema(values, period):
    out = []
    current = 0.0
    k = 2.0 / (period + 1)
    for i, value in enumerate(values):
        if i + 1 < period:
            current = 0.0
        elif i + 1 == period:
            current = sum(values[:period]) / period
        else:
            current = value * k + current * (1 - k)
        out.append(current)
    return out


def ema_action(signal, held):
    if not signal["ready"]:
        return None
    if not held and signal["fast"] > signal["slow"] * 1.00015:
        return 1
    if held and signal["fast"] < signal["slow"]:
        return 0
    return None


def form(data, days):
    closes = [float(data["prices"]["SPY"][d]["close"]) for d in days]
    fast, slow = ema(closes, 15), ema(closes, 30)
    signals = {d: {"fast": fast[i], "slow": slow[i], "ready": i >= 29} for i, d in enumerate(days)}
    cal = old.calendar().index
    month_ends = {str(group.iloc[-1].date()) for _, group in pd.Series(cal, index=cal).groupby(cal.to_period("M"))}
    decision_dates = ["2014-12-31"] + [d for d in days if d in month_ends and d < days[-1]]
    formation = {}
    mtum_dates = sorted(data["prices"]["MTUM"])
    for day in decision_dates:
        available = [d for d in mtum_dates if d <= day][-64:]
        assert len(available) == 64
        prices = np.array([float(data["prices"]["MTUM"][d]["close"]) for d in available])
        returns = prices[1:] / prices[:-1] - 1
        vol = float(np.std(returns, ddof=1) * np.sqrt(252))
        weight = min(1., .15 / vol) if vol else 1.
        formation[day] = {"weights": {**{s + "_monthly": {s: 1} for s in ["SPY", "QQQ", "QUAL", "MTUM"]},
                                         "quality_momentum": {"QUAL": .5, "MTUM": .5}, "cash": {},
                                         "MTUM_vol15_63": {"MTUM": weight}},
                          "risk": {"volatility": vol, "weight": weight, "last_input": available[-1], "first_input": available[0]}}
    return signals, formation


def simulate(name, capital, cost, data, signals, formation, sessions, settle, pay, sell_fee_from_proceeds=False):
    with localcontext() as ctx:
        ctx.prec = 40
        return _simulate(name, capital, cost, data, signals, formation, sessions, settle, pay, sell_fee_from_proceeds)


def _simulate(name, capital, cost, data, signals, formation, sessions, settle, pay, sell_fee_from_proceeds):
    # Same cash/order chronology as the sealed ETF ledger, with explicit capital.
    floor = lambda x: int(x.to_integral_value(rounding=ROUND_FLOOR))
    symbols = sorted(data["prices"])
    cash = D(capital)
    positions = {s: 0 for s in symbols}
    receivables, events, curve, orders = {}, [], [], []
    fee_rate, slip, minimum = D(cost["fee_bps"]) / 10000, D(cost["slippage_bps"]) / 10000, D(cost["minimum_fee"])
    last_hash = "0" * 64

    def emit(event):
        nonlocal last_hash
        last_hash = old_account.event_hash(last_hash, event)
        events.append({**event, "hash": last_hash})

    prior, prior_nav = "2014-12-31", D(capital)
    for day in sessions:
        for key, claim in list(receivables.items()):
            if claim["due"] is not None and claim["due"] < day:
                cash += D(claim["amount"])
                emit({"day": day, "phase": "open", "kind": "release", "id": key, "amount": claim["amount"]})
                del receivables[key]
        for symbol in symbols:
            action = data["dividends"][symbol].get(day)
            if action:
                amount = D(action["amount"]) * D(".7") * positions[symbol]
                key = symbol + ":div:" + day
                receivables[key] = {"kind": "dividend", "amount": str(amount), "due": pay[symbol, day]}
                emit({"day": day, "phase": "preopen", "kind": "dividend", "id": key, "symbol": symbol,
                      "quantity": positions[symbol], "amount": str(amount), "per_share": action["amount"], "due": pay[symbol, day]})
        weights = None
        if name == "lean_ema15_30":
            action = ema_action(signals[prior], positions["SPY"]) if prior in signals else None
            if action is not None:
                weights = {"SPY": action}
        elif prior in formation:
            weights = formation[prior]["weights"][name]
        if weights is not None:
            desired = {s: floor(D(weights.get(s, 0)) * prior_nav / D(data["prices"][s][prior]["close"])) for s in symbols}
            diffs = {s: desired[s] - positions[s] for s in symbols}
            for side in [-1, 1]:
                for symbol in symbols:
                    if diffs[symbol] * side <= 0:
                        continue
                    bar, previous_bar = data["prices"][symbol][day], data["prices"][symbol][prior]
                    capacity = floor(D(previous_bar["volume"]) * D(".001")) if D(bar["volume"]) > 0 else 0
                    requested = abs(diffs[symbol])
                    quantity = min(requested, capacity)
                    price = D(bar["open"]) * (1 + slip * side)
                    if side == 1:
                        quantity = min(quantity, floor(cash / (price * (1 + fee_rate))))
                    elif sell_fee_from_proceeds:
                        if quantity * price < max(minimum, quantity * price * fee_rate):
                            quantity = 0
                    elif cash < minimum:
                        quantity = 0
                    elif fee_rate:
                        quantity = min(quantity, floor(cash / (price * fee_rate)))
                    quantity = max(0, quantity)
                    while quantity and not (side == -1 and sell_fee_from_proceeds) and (quantity * price + max(minimum, quantity * price * fee_rate) if side == 1 else max(minimum, quantity * price * fee_rate)) > cash:
                        quantity -= 1
                    orders.append({"decision_day": prior, "day": day, "symbol": symbol, "side": side, "prior_nav": str(prior_nav),
                                   "weight": str(weights.get(symbol, 0)), "desired": desired[symbol], "requested": requested,
                                   "capacity": capacity, "filled": quantity, "expired": requested - quantity, "price": str(price)})
                    if not quantity:
                        continue
                    notional = quantity * price
                    fee = max(minimum, notional * fee_rate)
                    positions[symbol] += side * quantity
                    if side == 1 or not sell_fee_from_proceeds:
                        cash -= fee
                    due = None
                    if side == 1:
                        cash -= notional
                    else:
                        due = settle[day]
                        receivables[symbol + ":sale:" + day] = {"kind": "sale", "amount": str(notional - fee if sell_fee_from_proceeds else notional), "due": due}
                    emit({"day": day, "phase": "open", "kind": "fill", "symbol": symbol, "side": side, "quantity": quantity,
                          "price": str(price), "fee": str(fee), "due": due, "slippage": str(quantity * D(bar["open"]) * slip)})
        for key, claim in list(receivables.items()):
            if claim["due"] is not None and claim["due"] <= day:
                cash += D(claim["amount"])
                emit({"day": day, "phase": "close", "kind": "release", "id": key, "amount": claim["amount"]})
                del receivables[key]
        market = sum(positions[s] * D(data["prices"][s][day]["close"]) for s in symbols)
        nav = cash + market + sum((D(r["amount"]) for r in receivables.values()), D(0))
        assert cash >= 0 and nav > 0 and all(isinstance(q, int) and q >= 0 for q in positions.values())
        curve.append({"date": day, "nav": str(nav), "cash": str(cash), "market_value": str(market),
                      "receivables": {k: dict(v) for k, v in receivables.items()}, "positions": dict(positions),
                      "gross": str(market / nav), "last_event_hash": last_hash})
        prior, prior_nav = day, nav
    return {"events": events, "curve": curve, "orders": orders, "last_hash": last_hash, "initial_cash": capital,
            "mode": "OFFLINE_RESEARCH_ONLY", "native_engine_parity_verified": False, "orders_enabled": False,
            "sell_fee_from_proceeds": sell_fee_from_proceeds}


def metrics(result):
    initial = result["initial_cash"]
    curve = result["curve"]
    nav = np.array([initial] + [float(r["nav"]) for r in curve])
    fills = [e for e in result["events"] if e["kind"] == "fill"]
    years = ((pd.Timestamp(curve[-1]["date"]) - pd.Timestamp(curve[0]["date"])).days + 1) / 365.2425
    blocks, previous = {}, initial
    for label, start, end in read(HERE / "baseline_protocol.json")["blocks"]:
        value = float([r["nav"] for r in curve if start <= r["date"] <= end][-1])
        blocks[label] = value / previous - 1
        previous = value
    nav_by_date = {r["date"]: float(r["nav"]) for r in curve}
    turnover = sum(e["quantity"] * float(e["price"]) / nav_by_date[e["day"]] for e in fills) / years
    return {"return": float(nav[-1] / initial - 1), "cagr": float((nav[-1] / initial) ** (1 / years) - 1),
            "max_close_drawdown": float((1 - nav / np.maximum.accumulate(nav)).max()), "end_nav": float(nav[-1]),
            "average_gross": float(np.mean([float(r["gross"]) for r in curve])), "block_returns": blocks,
            "annual_traded_notional_over_daily_nav": turnover, "fees": sum(float(e["fee"]) for e in fills),
            "slippage": sum(float(e["slippage"]) for e in fills), "fills": len(fills), "sessions": len(curve),
            "cash_limited_orders": sum(o["filled"] < min(o["capacity"], o["requested"]) for o in result["orders"]),
            "sell_cash_limited_orders": sum(o["side"] == -1 and o["filled"] < min(o["capacity"], o["requested"]) for o in result["orders"]),
            "capacity_binding_orders": sum(o["capacity"] < o["requested"] for o in result["orders"]),
            "expired_quantity": sum(o["expired"] for o in result["orders"])}


def source_rule_check(signals):
    """Execute the vendored upstream on_data using isolated, nontrading stubs."""
    source = (HERE / "upstream/MovingAverageCrossAlgorithm.py").read_text().replace("from AlgorithmImports import *", "")
    namespace = {"QCAlgorithm": object}
    exec(compile(source, "vendored_LEAN_MovingAverageCrossAlgorithm.py", "exec"), namespace)
    count = 0
    for day, signal in signals.items():
        for held in (0, 1):
            algorithm = namespace["MovingAverageCrossAlgorithm"]()
            algorithm.slow = SimpleNamespace(is_ready=signal["ready"], current=SimpleNamespace(value=signal["slow"]))
            algorithm.fast = SimpleNamespace(current=SimpleNamespace(value=signal["fast"]))
            algorithm.previous = None
            algorithm.time = datetime.fromisoformat(day)
            algorithm.portfolio = {"SPY": SimpleNamespace(quantity=held)}
            algorithm.securities = {"SPY": SimpleNamespace(price=1)}
            actions = []
            algorithm.set_holdings = lambda symbol, weight: actions.append(int(weight))
            algorithm.liquidate = lambda symbol: actions.append(0)
            algorithm.log = lambda message: None
            algorithm.on_data(None)
            expected = ema_action(signal, held)
            assert actions == ([] if expected is None else [expected]), (day, held, actions, expected)
            count += 1
    return {"source_on_data_state_checks": count, "status": "PASS", "scope": "on_data decisions with supplied indicator values; not LEAN runtime"}


def verify_ledger(result, data, cost):
    """Independent event replay checks cash, claims, shares, NAV and hash chain."""
    with localcontext() as ctx:
        ctx.prec = 50
        cash = D(result["initial_cash"])
        positions = {s: 0 for s in data["prices"]}
        claims = {}
        by_day = {}
        last = "0" * 64
        fills = 0
        for event in result["events"]:
            body = {k: v for k, v in event.items() if k != "hash"}
            assert old_account.event_hash(last, body) == event["hash"]
            last = event["hash"]
            by_day.setdefault(event["day"], []).append(event)
        max_diff = D(0)
        for row in result["curve"]:
            day = row["date"]
            for event in by_day.get(day, []):
                if event["kind"] == "fill":
                    s, q, side = event["symbol"], event["quantity"], event["side"]
                    expected_price = D(data["prices"][s][day]["open"]) * (1 + side * D(cost["slippage_bps"]) / 10000)
                    fee = max(D(cost["minimum_fee"]), q * expected_price * D(cost["fee_bps"]) / 10000)
                    assert expected_price == D(event["price"]) and fee == D(event["fee"])
                    if side == 1:
                        cash -= q * expected_price + fee
                    else:
                        if result.get("sell_fee_from_proceeds", False):
                            claims[s + ":sale:" + day] = q * expected_price - fee
                        else:
                            cash -= fee
                            claims[s + ":sale:" + day] = q * expected_price
                    positions[s] += side * q
                    assert cash >= 0 and positions[s] >= 0
                    fills += 1
                elif event["kind"] == "dividend":
                    expected = positions[event["symbol"]] * D(event["per_share"]) * D(".7")
                    assert expected == D(event["amount"])
                    claims[event["id"]] = expected
                elif event["kind"] == "release":
                    cash += claims.pop(event["id"])
            market = sum(q * D(data["prices"][s][day]["close"]) for s, q in positions.items())
            nav = cash + market + sum(claims.values(), D(0))
            max_diff = max(max_diff, abs(nav - D(row["nav"])), abs(cash - D(row["cash"])))
            assert positions == row["positions"]
            assert abs(nav - D(row["nav"])) < D("1e-25")
            assert abs(cash - D(row["cash"])) < D("1e-25")
            assert set(claims) == set(row["receivables"])
        return {"days": len(result["curve"]), "fills": fills, "max_cash_or_nav_difference_usd": str(max_diff), "status": "PASS"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sell-fee-from-proceeds", action="store_true",
                        help="registered posthoc sensitivity only; net sales still settle on original date")
    args = parser.parse_args()
    if args.freeze:
        freeze()
        print("Frozen baseline_protocol.json before results")
        return
    if args.output is None:
        parser.error("--output required; choose a new directory")
    protocol = read(HERE / "baseline_protocol.json")
    if args.sell_fee_from_proceeds:
        sensitivity = read(HERE / "sell_fee_sensitivity_protocol.json")
        assert sensitivity["parent_protocol_sha256"] == sha(HERE / "baseline_protocol.json")
        assert sensitivity["v1_implementation_sha256"] == sha(HERE / "baseline_v1.py")
    for path, digest in protocol["inputs"].items():
        assert sha(ROOT / path) == digest, path
    # Prevent accidental network access by the offline reproduction process.
    import socket
    def no_network(*args, **kwargs):
        raise RuntimeError("Network is disabled in the research reproduction")
    socket.socket.connect = no_network
    socket.create_connection = no_network
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / "run_receipt.json", {"started_at_utc": datetime.now(timezone.utc).isoformat(),
         "protocol_sha256": sha(HERE / "baseline_protocol.json"), "implementation_sha256": sha(__file__),
         "command": sys.argv, "python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
         "sell_fee_from_proceeds": args.sell_fee_from_proceeds,
         "sensitivity_protocol_sha256": sha(HERE / "sell_fee_sensitivity_protocol.json") if args.sell_fee_from_proceeds else None,
         "orders_enabled": False, "network_disabled": True})
    data = read(OLD / "data.json")
    assert data["data_admission_sha256"] == sha(OLD / "data_admission_v2.json")
    days, settles, pays = old.clocks(data)
    signals, formation = form(data, days)
    save(args.output / "signals.json", signals)
    save(args.output / "formation.json", formation)
    save(args.output / "signal_source_verification.json", source_rule_check(signals))
    summaries, checks = [], []
    for capital in protocol["capital_usd"]:
        for cost_name, cost in protocol["costs"].items():
            for name in NAMES:
                result = simulate(name, capital, cost, data, signals, formation, days, settles, pays, args.sell_fee_from_proceeds)
                key = f"{capital}__{cost_name}__{name}"
                check = verify_ledger(result, data, cost)
                # Existing 100k engine controls must be identical, not just similar CAGR.
                if capital == 100000 and name in NAMES[2:] and not args.sell_fee_from_proceeds:
                    expected = old_account.simulate(name, cost, data, formation, days, settles, pays)
                    for field in ["curve", "events", "orders", "last_hash"]:
                        assert result[field] == expected[field], (key, field)
                    check["old_ledger_exact_parity"] = True
                checks.append({"account": key, **check})
                with gzip.open(args.output / (key + ".json.gz"), "wt", encoding="utf-8") as f:
                    json.dump(result, f, sort_keys=True, separators=(",", ":"), allow_nan=False)
                summary = {"account": key, "name": name, "capital_usd": capital, "cost": cost_name, **metrics(result)}
                summaries.append(summary)
                print(json.dumps({k: summary[k] for k in ["account", "cagr", "max_close_drawdown", "fills"]}), flush=True)
    for item in summaries:
        spy = next(x for x in summaries if x["capital_usd"] == item["capital_usd"] and x["cost"] == item["cost"] and x["name"] == "SPY_monthly")
        item["cagr_excess_spy"] = item["cagr"] - spy["cagr"]
        item["historical_holdout_excess_spy"] = item["block_returns"]["historical_holdout_already_seen"] - spy["block_returns"]["historical_holdout_already_seen"]
        item["historical_screen_pass"] = item["cagr_excess_spy"] > 0 and item["max_close_drawdown"] <= .35 and item["historical_holdout_excess_spy"] > 0
        item["paper_admission"] = False
    save(args.output / "summary.json", {"accounts": summaries, "completed_at_utc": datetime.now(timezone.utc).isoformat(), "orders_enabled": False})
    save(args.output / "verification.json", {"accounts": checks, "status": "PASS", "native_engine_parity_verified": False,
         "total_days": sum(x["days"] for x in checks), "total_fills": sum(x["fills"] for x in checks)})
    for path, digest in protocol["inputs"].items():
        assert sha(ROOT / path) == digest, path


if __name__ == "__main__":
    main()
