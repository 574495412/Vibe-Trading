"""Reconcile native risk observations to recorded fills, not hypothetical trades."""

from collections import defaultdict
import json
import math

import pandas as pd

from common import read, save


def audit_guard(row, run, cfg, data):
    fills = [json.loads(x) for x in (run / "artifacts/fills.jsonl").read_text().splitlines()]
    path = run / "artifacts/profit_guard.json"
    if row["policy"] == "off":
        assert not cfg["equity_profit_guard"] and not path.exists()
        assert not any(f["reason"] == "profit_guard" for f in fills)
        return {"enabled": False, "risk_fill_indices": [], "observations": 0}
    assert cfg["equity_profit_guard"] and path.exists()
    journal = read(path)
    events, executions, actions, byday = (defaultdict(list) for _ in range(4))
    for e in journal:
        events[e["date"]].append(e)
        if e["event"] == "execute":
            executions[e["date"]].append(e)
    for e in read(run / "artifacts/corporate_action_journal.json"):
        actions[e["processed_session"]].append(e)
    for i, f in enumerate(fills):
        byday[f["timestamp"][:10]].append((i, f))
    positions, states = {}, {}
    risk_indices = set()
    observations = arms = 0
    maximum_error = 0.0
    prefix = row["market"].lower()
    slip = cfg["slippage_" + prefix]
    rate = cfg["hk_all_in_fee_bps"] / 10000 if prefix == "hk" else cfg["us_commission"]
    minimum = cfg["hk_minimum_fee"] if prefix == "hk" else cfg["us_minimum_fee"]

    def check(a, b):
        nonlocal maximum_error
        error = abs(a - b)
        maximum_error = max(maximum_error, error)
        assert error < 1e-7, (row["key"], a, b)

    days = pd.read_csv(run / "artifacts/equity.csv", index_col=0).index
    for day in days:
        for a in actions[day]:
            s = a["symbol"]
            if a["kind"] == "dividend" or not a["held_size"]:
                continue
            if a["kind"] == "split":
                assert not a.get("fractional_size", 0), "fractional risk attribution needs explicit support"
                positions[s]["quantity"] *= a["ratio"]
                positions[s]["entry_price"] /= a["ratio"]
            else:
                raise AssertionError("New held nondividend action requires explicit guard reconciliation")
        for e in events[day]:
            if e["event"] == "cancel":
                if e["reason"] == "corporate_action":
                    assert any(a["symbol"] == e["symbol"] and a["kind"] != "dividend" for a in actions[day])
                else:
                    assert e["reason"] == "campaign_changed"
                states.pop(e["symbol"], None)
        for e in executions[day]:
            previous = states[e["symbol"]]
            assert previous["pending"] and previous["observed_date"] == e["observation_date"] < day
            assert e["entry_time"] == previous["entry_time"]
            actual = list(range(e["first_fill_index"], e["first_fill_index"] + e["fill_count"]))
            for index in actual:
                assert index not in risk_indices
                risk_indices.add(index)
                fill = fills[index]
                assert fill["timestamp"][:10] == day and fill["symbol"] == e["symbol"]
                assert fill["signed_quantity"] < 0 and fill["action"] in {"reduce", "close"}
                assert not any(f["signed_quantity"] > 0 and f["symbol"] == fill["symbol"] for _, f in byday[day])
        terminal_fills = []
        for i, f in byday[day]:
            if f["reason"] == "end_of_backtest":
                terminal_fills.append(f)
                continue
            s, q, price, fee = f["symbol"], f["signed_quantity"], f["execution_price"], f["fee"]
            if f["reason"] == "profit_guard":
                assert i in risk_indices
            if f["action"] == "open":
                assert s not in positions and q > 0
                positions[s] = {"quantity": q, "entry_price": price, "entry_fee": fee,
                    "realized": 0.0, "initial": q * price, "entry_time": pd.Timestamp(f["timestamp"]).isoformat()}
            elif f["action"] == "increase":
                p = positions[s]
                p["entry_price"] = (p["entry_price"] * p["quantity"] + q * price) / (p["quantity"] + q)
                p["quantity"] += q
                p["entry_fee"] += fee
            else:
                p = positions[s]
                allocation = p["entry_fee"] * (-q / p["quantity"])
                p["realized"] += -q * (price - p["entry_price"]) - allocation - fee
                p["entry_fee"] -= allocation
                p["quantity"] += q
                if f["action"] == "close":
                    check(p["quantity"], 0)
                    del positions[s]
        for e in events[day]:
            if e["event"] != "observe":
                continue
            observations += 1
            s = e["symbol"]
            p = positions[s]
            assert e["entry_time"] == p["entry_time"] and e["observed_date"] == day
            close = float(data[s].loc[day, "close"])
            liquidation_price = close * (1 - slip)
            fee = max(p["quantity"] * liquidation_price * rate, minimum)
            pnl = p["realized"] + p["quantity"] * (liquidation_price - p["entry_price"]) - p["entry_fee"] - fee
            for a, b in [(e["quantity"], p["quantity"]), (e["entry_price"], p["entry_price"]),
                (e["remaining_entry_fee"], p["entry_fee"]), (e["realized_net_pnl"], p["realized"]),
                (e["initial_notional"], p["initial"]), (e["liquidation_price"], liquidation_price),
                (e["close"], close), (e["exit_fee"], fee), (e["net_liquidation_pnl"], pnl)]:
                check(a, b)
            state = states.get(s)
            if state is None or state["entry_time"] != p["entry_time"]:
                state = {"entry_time": p["entry_time"], "armed": False, "pending": False,
                    "peak": None, "allowance": None, "arm_date": None}
            assert cfg["equity_profit_guard_mode"] == "stepped20_25_40"
            was_armed = state["armed"]
            gains = [(boundary, floor) for boundary, floor in [(20,7),(25,15),(40,25)]
                     if pnl > (boundary / 100) * p["initial"]]
            if gains:
                threshold, floor = gains[-1]
                if not was_armed:
                    state.update(armed=True, peak=pnl, arm_date=day)
                    arms += 1
                state["locked_pnl"] = max(state.get("locked_pnl",0.0), floor * p["initial"] / 100)
            if state["armed"]:
                state["peak"] = max(state["peak"],pnl)
                state["pending"] = state["pending"] or pnl <= state["locked_pnl"]
                check(e["locked_pnl"],state["locked_pnl"])
            else:
                assert "locked_pnl" not in e
            for k in ["armed", "pending", "arm_date"]:
                assert e[k] == state[k]
            for k in ["peak", "allowance"]:
                assert e[k] is None if state[k] is None else math.isclose(e[k], state[k], abs_tol=1e-7)
            state["observed_date"] = day
            states[s] = state
        for e in executions[day]:
            check(e["remaining_quantity"], positions.get(e["symbol"], {}).get("quantity", 0.0))
        # Native terminal liquidation follows the final close observation.
        for f in terminal_fills:
            assert f["action"] == "close" and day == days[-1]
            check(positions[f["symbol"]]["quantity"], -f["signed_quantity"])
            del positions[f["symbol"]]
    assert not positions
    stats = {"enabled": True, "observations": observations, "arm_count": arms,
        "exit_attempts": sum(map(len, executions.values())), "risk_fill_indices": sorted(risk_indices),
        "max_observation_reconciliation_error": maximum_error, "causal_previous_close_checked": True,
        "actual_fills_only": True}
    save(run / "verified_profit_guard.json", stats)
    return stats
