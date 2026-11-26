"""Read-only reconciliation of source requests against actual native fills/book."""
from collections import defaultdict
import math
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, read, save


def audit(row):
    run = Path(row["run_dir"]); art = run / "artifacts"
    cfg = read(run / "config.json")
    assert cfg["us_cash_day_orders"] and cfg["position_adjustment"] == "hold"
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    journal = read(art / "cash_day_orders.json")
    plans = {r["date"]: r for r in journal if r["event"] == "plan"}
    assert len(plans) == 877
    fills = [read_line for line in (art / "fills.jsonl").read_text().splitlines()
             for read_line in [__import__("json").loads(line)]]
    orders = {r["first_fill_index"]: r["order"] for r in journal if r.get("fill_count") == 1}
    by_day = defaultdict(list)
    for i, fill in enumerate(fills): by_day[fill["timestamp"][:10]].append((i, fill))
    actions = defaultdict(list)
    for action in read(art / "corporate_action_journal.json"): actions[action["processed_session"]].append(action)
    equity = pd.read_csv(art / "equity.csv", index_col=0, parse_dates=True)
    dates = ["2023-03-31"] + list(equity.index.strftime("%Y-%m-%d"))
    held = {}
    pending_owned = {}
    successor_checks = []
    request_checks = 0
    for index, day in enumerate(dates):
        ts = pd.Timestamp(day)
        for action in actions[day]:
            if action.get('successor_processing_phase')=='close': continue
            if action["kind"] == "merger" and not action.get("child"):
                held.pop(action["symbol"], None)
            else:
                assert action["held_size"] == 0, "No unmodeled source policy unit transformation"
        for fill_index, fill in by_day[day]:
            symbol = fill["symbol"]
            if fill["action"] == "open":
                assert symbol not in held and fill["signed_quantity"] > 0
                order = orders[fill_index]
                held[symbol] = dict(quantity=int(fill["signed_quantity"]), entry_index=index,
                                    campaign_id=order["id"], terms=order["metadata"])
            elif symbol in pending_owned:
                assert fill['reason']=='modeled_delivered_share_sale' and day > pending_owned[symbol]['date']
                assert fill['signed_quantity']==-pending_owned[symbol]['quantity']
                del pending_owned[symbol]
                continue
            else:
                assert fill["signed_quantity"] == -held[symbol]["quantity"]
                del held[symbol]
        for action in actions[day]:
            if action.get('successor_processing_phase')!='close': continue
            parent,child=action['symbol'],action['child']
            position=held.pop(parent)
            assert child not in held and child not in pending_owned
            assert position['quantity']==action['held_size']
            retirement=[j for j in journal if j['event']=='retire_sourced_successor_campaign' and j['date']==day and j['symbol']==parent]
            assert len(retirement)==1 and retirement[0]['campaign']['id']==position['campaign_id']
            pending_owned[child]={'quantity':position['quantity'],'date':day}
            successor_checks.append({'date':day,'parent':parent,'child':child,'quantity':position['quantity']})
        if day not in plans:
            assert day == "2026-09-30"
            continue
        plan = plans[day]
        expected_equity = cfg["initial_cash"] if index == 0 else equity.at[ts, "equity"]
        assert abs(plan["equity"] - expected_equity) < 1e-7
        expected = []
        future_exits = 0
        for symbol, position in sorted(held.items()):
            terms = position["terms"]
            age = index - position["entry_index"] + 1
            assert 1 <= age <= 3
            base = dict(symbol=symbol, quantity=position["quantity"], campaign_id=position["campaign_id"])
            if float(data[symbol].at[ts, "close"]) >= terms["target"]:
                expected.append(dict(base, kind="sell_open")); future_exits += 1
            else:
                expected.append(dict(base, kind="sell_stop", price=terms["stop"]))
                if age == 3: expected.append(dict(base, kind="sell_close"))
        available_slots = max(0, 10-len(held)+future_exits)
        candidates = []
        for symbol, frame in data.items():
            if symbol not in held and ts in frame.index and frame.at[ts, "mrl_candidate"] == 1.:
                candidates.append((float(frame.at[ts, "mrl_rsi3"]), symbol))
        for _, symbol in sorted(candidates)[:available_slots]:
            frame = data[symbol]
            trigger, stop = frame.at[ts, "mrl_limit"], frame.at[ts, "mrl_stop"]
            quantity = min(math.floor(plan["equity"]*.02/max(.10, trigger-stop)), math.floor(plan["equity"]*.10/trigger))
            if quantity > 0: expected.append(dict(symbol=symbol, quantity=quantity, kind="buy_limit", price=trigger))
        assert len(plan["orders"]) == len(expected)
        for actual, wanted in zip(plan["orders"], expected, strict=True):
            for key, value in wanted.items(): assert actual[key] == value, (day, key, actual, wanted)
            assert actual["observed_at"] == ts.isoformat()
            request_checks += 1
    assert not held and not pending_owned
    statuses = defaultdict(int)
    for record in journal:
        if record["event"] == "resolve": statuses[record["status"]] += 1
    extra_cost = sum(abs(fills[r["first_fill_index"]]["signed_quantity"]) * r.get("slippage_cost_in_fee_per_share", 0)
                     for r in journal if r.get("fill_count") == 1)
    return dict(case=row["key"], source_close_plans_checked=877, source_order_requests_checked=request_checks,
                actual_native_resolved_fills=len(orders), sourced_close_successors_checked=successor_checks, resolution_status_counts=dict(statuses),
                modeled_limit_liquidity_cost_in_native_fees=extra_cost,
                source_slots_priority_risk_sizing_stops_targets_age_and_actual_campaigns_reconciled=True,
                no_external_account_return_source=True)


def main():
    accounts = read(HERE / "runtime/accounts_v1/accounts.json")
    results = [audit(r) for r in accounts if r["policy"] == "mrl_source" and r["status"] == "ok"]
    save(HERE / "native_day_policy_audit.json", results)
    print("NATIVE_DAY_POLICY_AUDITS", len(results), flush=True)


if __name__ == "__main__": main()
