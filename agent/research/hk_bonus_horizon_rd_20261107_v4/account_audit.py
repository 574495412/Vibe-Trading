"""Audit recorded native artifacts; adapted from the prior audited ledger checker.

No selection, sizing, account simulation or hypothetical fills establish returns.
The scalar target sort only checks the actual native target artifact.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from common import read, sha

def audit_account(row, prepared, protocol, db):
    run = Path(row["run_dir"])
    cfg = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    for file, key in [("config.json", "config_sha256"), ("code/signal_engine.py", "signal_sha256"), ("data_bridge.yaml", "bridge_sha256")]:
        assert sha(run / file) == provenance[key]
    receipt = read(run / "backtest_tool_receipt.json")
    benches = db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)).fetchall()
    state = read(run / "state.json")["status"]
    if row["status"] != "ok":
        assert state == "failed" or state == "failure", state
        assert not benches and receipt["bench_record"]["status"] == "skipped"
        text = receipt.get("stderr", "") + "\n" + receipt.get("stdout", "")
        errors = [line for line in text.splitlines() if line.startswith(("ValueError:", "RuntimeError:"))]
        return {**row, "complete": False, "failure_reason": errors[-1] if errors else text[-1000:], "return_evidence": "UNKNOWN"}
    assert receipt["status"] == "ok" and state == "success"
    assert len(benches) == 1 and benches[0]["run_dir"] == str(run) and benches[0]["bench_type"] == "initial"
    assert row["bench"]["status"] == "recorded"
    card = read(run / "run_card.json")
    assert card["backtest"]["initial_cash"] == cfg["initial_cash"]
    assert card["backtest"]["end_date"] == cfg["end_date"]
    artifacts = run / "artifacts"
    equity = pd.read_csv(artifacts / "equity.csv", index_col=0, parse_dates=True)
    targets = pd.read_csv(artifacts / "target_positions.csv", index_col=0, parse_dates=True)
    metric = pd.read_csv(artifacts / "metrics.csv").iloc[0]
    rules = protocol["windows"][row["window"]] | {"top_k":protocol["top_k"],"budget":protocol["budget"],"replay_split":protocol["split"]}
    assert str(equity.index[0].date()) == rules["start"] and str(equity.index[-1].date()) == rules["end"]
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    field = f"score_{row['policy']}"
    benchmark = row["policy"] == "benchmark"
    dates = prepared["calendars"][row["window"]][str(row["horizon"])][str(row["offset"])]["decisions"]
    executions = prepared["calendars"][row["window"]][str(row["horizon"])][str(row["offset"])]["executions"]
    if benchmark:
        dates, executions = [cfg["start_date"]], [rules["start"]]
    assert cfg["rebalance_mask"] == executions
    # An independent scalar lexicographic sort verifies ties and next-session
    # target timing across the entire output, including non-rebalance days.
    expected = pd.DataFrame(np.nan, index=targets.index, columns=targets.columns)
    for decision, execution in zip(dates, executions, strict=True):
        values = {s: f.loc[decision, field] for s, f in data.items() if pd.Timestamp(decision) in f.index} if not benchmark else {}
        ordered = sorted((s for s, value in values.items() if pd.notna(value)), key=lambda s: (-values[s], s))
        selected = ordered[:rules["top_k"]] if len(ordered) >= rules["top_k"] else []
        expected.loc[execution] = 0.0
        if benchmark:
            expected.loc[execution, cfg["codes"][0]] = rules["budget"]
        else:
            expected.loc[execution, selected] = rules["budget"] / rules["top_k"]
    expected = expected.ffill().fillna(0.0)
    target_error = float((expected - targets).abs().to_numpy().max())
    assert target_error < 1e-10, (row["key"], target_error)
    prefix = row["market"].lower()
    fills = [json.loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()]
    by_day = defaultdict(list)
    for fill in fills:
        by_day[fill["timestamp"][:10]].append(fill)
    actions = defaultdict(list)
    for action in read(artifacts / "corporate_action_journal.json"):
        actions[action["processed_session"]].append(action)
    suspension = {(r["date"],r["symbol"]):r for r in read(artifacts/"suspension_journal.json")}
    cash_journal = {r["date"]: r for r in read(artifacts / "cash_account_journal.json")}
    settlement = pd.to_datetime(cfg[prefix + "_settlement_dates"])
    held = defaultdict(float)
    bonus_rights=[]
    bonus_journal=read(artifacts/"bonus_claim_journal.json")
    bonus_by_day=defaultdict(list)
    for r in bonus_journal:bonus_by_day[(r["date"],r["symbol"],r["entitlement_date"])].append(r)
    bonus_marks_checked=0
    bonus_exposure=[]
    potential_bonus_exposure=[]
    cash = float(cfg["initial_cash"])
    claims = []
    nav_errors, cash_errors, gross = [], [], []
    fees = slippage = notional = 0.0
    max_participation = 0.0

    def due(day):
        lag = 2 if prefix == "hk" or day < "2024-05-28" else 1
        return str(settlement[settlement > pd.Timestamp(day)][lag - 1].date())

    def unavailable(day):
        return sum(amount for pay, amount in claims if pay is None or day <= pay)

    def accrue(amount, pay):
        nonlocal cash
        if pay is None and row["claim"] == "zero":
            amount = 0.0
        cash += amount
        claims.append((pay, amount))

    def observed_mark(symbol, ts):
        day=str(ts.date())
        for halt in cfg.get("hk_suspensions",[]):
            if halt["symbol"]==symbol and max(halt["start"],halt["notice_date"])<=day and not (
                halt.get("resume","9999")<=day and halt.get("resumption_notice_date","9999")<=day):
                assert (day,symbol) in suspension
                record=suspension[(day,symbol)]
                mark=0. if cfg["hk_suspension_valuation"]=="zero" else float(data[symbol].loc[halt["last_trade_date"],"close"])
                assert abs(record["mark"]-mark)<1e-9 and abs(record["size"]-held[symbol])<1e-6
                return mark
        if ts in data[symbol].index:
            return float(data[symbol].loc[ts, "close"])
        past = data[symbol].loc[data[symbol].index < ts]
        for event in cfg["hk_corporate_actions"]:
            if (event["symbol"] == symbol and event.get("hk_cash_merger_contract")
                    and event.get("last_trade_date", "9999") < str(ts.date()) < event["date"]
                    and event.get("notice_date", "9999") <= str(ts.date())
                    and len(past) and str(past.index[-1].date()) == event["last_trade_date"]):
                return float(past.close.iloc[-1])
        raise AssertionError(f"Missing unadmitted held mark: {symbol} {ts}")

    for ts, nav in equity.iterrows():
        day = str(ts.date())
        for action in actions[day]:
            symbol = action["symbol"]
            quantity = held[symbol]
            assert abs(quantity - action["held_size"]) < 1e-6
            if action["kind"] == "dividend":
                extra=sum(c["quantity"] for c in bonus_rights if c["symbol"]==symbol and c["dividends_from"]<=action["date"] and c["rights_notice_date"]<action["date"])
                assert abs(action.get("bonus_claim_size",0)-extra)<1e-8
                assert abs(action.get("dividend_entitled_size",quantity+extra)-(quantity+extra))<1e-8
                accrue((quantity+extra) * float(action["amount"]), action.get("pay_date"))
            elif action["kind"] == "bonus":
                entitled=quantity*action["bonus_numerator"]/action["bonus_denominator"]
                assert abs(entitled-round(entitled))<1e-8
                assert action["tradable_bonus_quantity"]==0 and action["custody_status"]=="unconfirmed"
                assert abs(action["bonus_quantity"]-entitled)<1e-8
                assert action["custody_delivery_date"] is None and not action.get("pay_date")
                bonus_rights.append({**action,"quantity":float(round(entitled))})
            elif action["kind"] == "split":
                held[symbol] *= float(action["ratio"])
                if action.get("fractional_size"):
                    held[symbol] -= action["fractional_size"]
                    accrue(action["fractional_size"] * action["modeled_fractional_price"] - action["modeled_fractional_fee"], due(day))
                    fees += action["modeled_fractional_fee"]
            else:
                if action["kind"] == "merger":
                    held[symbol] = 0
                if action.get("child"):
                    held[action["child"]] += quantity * float(action["ratio"])
                if float(action.get("amount", 0)):
                    extra=sum(c["quantity"] for c in bonus_rights if c["symbol"]==symbol and c["dividends_from"]<=action["date"] and c["rights_notice_date"]<action["date"])
                assert abs(action.get("bonus_claim_size",0)-extra)<1e-8
                assert abs(action.get("dividend_entitled_size",quantity+extra)-(quantity+extra))<1e-8
                accrue((quantity+extra) * float(action["amount"]), action.get("pay_date"))
        used = defaultdict(float)
        for fill in by_day[day]:
            symbol, qty = fill["symbol"], fill["signed_quantity"]
            terminal = fill["reason"] == "end_of_backtest"
            action_fill = fill["reason"] == "modeled_delivered_share_sale"
            if not terminal and not action_fill:
                assert day in cfg["rebalance_mask"]
                lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1
                assert abs(qty / lot - round(qty / lot)) < 1e-7
            price = float(data[symbol].loc[ts, "close" if terminal else "open"])
            expected_price = price * (1 + math.copysign(cfg["slippage_" + prefix], qty))
            assert abs(expected_price - fill["execution_price"]) < 1e-7
            value = qty * fill["execution_price"]
            rate = cfg["hk_all_in_fee_bps"] / 10000 if prefix == "hk" else cfg["us_commission"]
            minimum = cfg["hk_minimum_fee"] if prefix == "hk" else cfg["us_minimum_fee"]
            fee = max(abs(value) * rate, minimum)
            assert abs(fee - fill["fee"]) < 1e-6
            assert abs(abs(value) - fill["notional"]) < 1e-6
            if prefix == "hk":
                previous = settlement[settlement < ts][-1]
                assert previous in data[symbol].index
                assert not any(h["symbol"]==symbol and h["start"]<=day<h.get("resume","9999") for h in cfg.get("hk_suspensions",[]))
                capacity = float(data[symbol].loc[previous, "volume"]) * cfg["equity_max_previous_volume_fraction"]
                used[symbol] += abs(qty)
                assert used[symbol] <= capacity + 1e-8 and data[symbol].loc[ts, "volume"] > 0
                max_participation = max(max_participation, used[symbol] / capacity)
            if qty > 0:
                assert cash - unavailable(day) + 1e-6 >= value + fee
            else:
                claims.append((due(day), -value - fee))
            cash -= value + fee
            held[symbol] += qty
            assert held[symbol] > -1e-6
            fees += fee
            slippage += abs(qty) * abs(fill["execution_price"] - price)
            notional += abs(value)
        rights_mark=0.;potential_mark=0.
        for claim in bonus_rights:
            symbol=claim["symbol"];quantity=claim["quantity"]
            assert ts in data[symbol].index
            potential_mark+=quantity*float(data[symbol].loc[ts,"close"])
            per_claim=bonus_by_day[(day,symbol,claim["date"])]
            bonus_marks_checked+=len(per_claim)
            assert len(per_claim)==2 and {r["field"] for r in per_claim}=={"open","close"}
            for r in per_claim:
                px=float(data[symbol].loc[ts,r["field"]])
                amount=px*quantity if row["bonus_value"]=="gross" else 0.
                assert r["spendable"] is False and r["custody_status"]=="unconfirmed"
                assert abs(r["quantity"]-quantity)<1e-8 and abs(r["observed_price"]-px)<1e-8 and abs(r["amount"]-amount)<1e-6
                if r["field"]=="close":rights_mark+=amount
        marks = sum(qty * observed_mark(symbol, ts) for symbol, qty in held.items() if qty > 1e-8)
        bonus_exposure.append(rights_mark/nav.equity);potential_bonus_exposure.append(potential_mark/nav.equity)
        nav_errors.append(abs(cash + marks + rights_mark - nav.equity))
        gross.append(marks / nav.equity)
        if ts != equity.index[-1]:  # terminal journal precedes close-out fills
            journal = cash_journal[day]
            cash_errors += [abs(cash + rights_mark - journal["capital_including_claims"]),
                            abs(cash - unavailable(day) - journal["available_cash"])]
    assert max(nav_errors) < 1e-5 and max(cash_errors, default=0) < 1e-5
    assert all(abs(qty) < 1e-7 for qty in held.values())
    final_claims=read(artifacts/"bonus_claims.json")
    assert bonus_marks_checked==len(bonus_journal)
    assert sorted((c["symbol"],c["entitlement_date"],c["quantity"]) for c in final_claims)==sorted((c["symbol"],c["date"],c["quantity"]) for c in bonus_rights)
    receivables=read(artifacts/"cash_receivables.json")
    for claim in final_claims:
        r=receivables[claim["receivable_index"]]
        assert r["kind"]=="unconfirmed_bonus_equity" and r["date"] is None
        px=float(data[claim["symbol"]].loc[equity.index[-1],"close"])
        assert abs(r["amount"]-(claim["quantity"]*px if row["bonus_value"]=="gross" else 0.))<1e-6
    decisions=read(artifacts/"capacity_decisions.json")
    clipped=sum(d["unfilled_quantity"]>1e-8 for d in decisions)
    for decision in decisions:
        ts=pd.Timestamp(decision["date"]);symbol=decision["symbol"]
        prior=settlement[settlement<ts][-1]
        limit=float(data[symbol].loc[prior,"volume"])*cfg["equity_max_previous_volume_fraction"] if prior in data[symbol].index else 0.
        if float(data[symbol].loc[ts,"volume"])<=0:limit=0.
        assert abs(limit-decision["prior_session_limit"])<1e-6
        assert decision["admitted_quantity"]<=limit+1e-7
        assert abs(decision["requested_quantity"]-decision["admitted_quantity"]-decision["unfilled_quantity"])<1e-6
        lot=cfg["hk_lot_sizes"][symbol]
        assert abs(decision["admitted_quantity"]/lot-round(decision["admitted_quantity"]/lot))<1e-7
        signed=sum(abs(f["signed_quantity"]) for f in by_day[decision["date"]] if f["symbol"]==symbol and f["reason"]!="end_of_backtest")
        assert signed<=decision["admitted_quantity"]+1e-7
    assert all(pd.Timestamp(day) in equity.index for day,symbol in suspension)
    values = np.r_[cfg["initial_cash"], equity.equity.to_numpy()]
    returns = values[1:] / values[:-1] - 1
    drawdown = float((values / np.maximum.accumulate(values) - 1).min())
    total = float(values[-1] / values[0] - 1)
    annual = float((1 + total) ** (252 / len(equity)) - 1)
    sharpe = float(returns.mean() / (returns.std(ddof=1) + 1e-10) * np.sqrt(252))
    for name, measured in [("total_return", total), ("annual_return", annual), ("max_drawdown", drawdown), ("sharpe", sharpe)]:
        assert abs(metric[name] - measured) < 2e-6, (row["key"], name)
        if name in benches[0].keys():
            assert abs(benches[0][name] - measured) < 2e-6
    split = pd.Timestamp(rules["replay_split"])
    segments = {}
    for name, portion in [("train", equity.loc[equity.index < split]), ("replay", equity.loc[equity.index >= split])]:
        if not len(portion):continue
        prior = equity.loc[equity.index < portion.index[0]]
        seed = float(prior.equity.iloc[-1]) if len(prior) else cfg["initial_cash"]
        path = np.r_[seed, portion.equity.to_numpy()]
        segments[name] = {"total_return": float(path[-1] / seed - 1),
                          "max_drawdown": float((path / np.maximum.accumulate(path) - 1).min())}
    return {
        **row, "complete": True, "final_value": float(values[-1]), "total_return": total,
        "calendar_cagr": float((1 + total) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1),
        "native_annual_return": annual, "max_drawdown": drawdown, "sharpe": sharpe,
        "pending_bonus_quantity":sum(c["quantity"] for c in final_claims),
        "terminal_bonus_valuation":rights_mark,
        "parent_positions_closed":True,"bonus_entitlements_closed":not final_claims,
        "bonus_delivery_evidence":"UNKNOWN" if final_claims else "NOT_APPLICABLE_NO_ENTITLEMENT",
        "broker_delivery_confirmed":False,
        "return_evidence":"CONDITIONAL_PENDING_BONUS_BOUND" if final_claims else "NATIVE_REPLAY_UNQUALIFIED",
        "average_bonus_claim_value_exposure":float(np.mean(bonus_exposure)),
        "average_bonus_underlying_notional_exposure":float(np.mean(potential_bonus_exposure)),
        "capacity_clipped_intents":clipped,"suspension_held_sessions":len(suspension),
        "fees": fees, "modeled_slippage": slippage, "two_sided_notional": notional,
        "average_gross_exposure": float(np.mean(gross)), "fill_count": len(fills), "equity_rows": len(equity),
        "target_cells_checked": int(targets.size), "max_target_error": target_error,
        "max_nav_error": max(nav_errors), "max_cash_error": max(cash_errors, default=0),
        "hk_max_capacity_fraction_of_limit": max_participation if prefix == "hk" else None,
        "native_average_closed_trade_holding_bars": float(metric.avg_holding_days), "segments": segments,
        "independent_oos": False, "deployment_qualified": False,
    }

