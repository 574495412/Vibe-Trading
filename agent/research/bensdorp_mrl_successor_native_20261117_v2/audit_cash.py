"""Independent scalar audit of native targets/fills/cash/claims/NAV, no hypothetical trading."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import math
import json
import numpy as np
import pandas as pd
import yaml
from common import read,save,sha

def source_mark(event,day,quotes):
    """Independent direct source-clock arithmetic, not the native valuation function."""
    assert day>=event['date'] and event['announcement_date']<event['date']
    known=bool(event['pay_date'] and event['pay_notice_date']<day)
    fixed=event['declared_currency']=='HKD'; converted=event.get('conversion_known_date','9999')<day
    if fixed: gross=event['declared_amount']; phase='declared_hkd'
    elif converted: gross=event['final_hkd_amount']; phase='final_conversion'
    else:
        available=[q for q in quotes if q['currency']==event['declared_currency'] and q['known_date']<day]
        assert available,('no available FX',event['dividend_id'],day)
        q=max(available,key=lambda q:q['date']); assert (pd.Timestamp(day)-pd.Timestamp(q['date'])).days<=14
        gross=event['declared_amount']*q['hkd_per_unit']; phase='observed_fx_estimate'
    return gross*(1-event['withholding_rate']),bool(known and (fixed or converted) and day>event['pay_date']),phase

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
    rules = protocol["markets"][row["market"]]
    assert str(equity.index[0].date()) == rules["start"] and str(equity.index[-1].date()) == rules["end"]
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    day_orders = bool(cfg.get("us_cash_day_orders"))
    if day_orders:
        assert cfg["position_adjustment"] == "hold" and "rebalance_mask" not in cfg
        assert targets.abs().to_numpy().max() == 0.
        selection_records = []
        target_error = 0.
    else:
        executions = prepared["calendars"][str(row["horizon"])]["executions"]
        assert cfg["rebalance_mask"] == executions
        from target_audit import expected_panel
        expected, selection_records = expected_panel(row, prepared, protocol, data, targets, artifacts)
        save(run / 'independent_selection_audit.json', selection_records)
        target_error = float((expected - targets).abs().to_numpy().max())
        assert target_error < 1e-10, (row["key"], target_error)
    prefix = row["market"].lower()
    fills = [json.loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()]
    day_records = read(artifacts / "cash_day_orders.json") if day_orders else []
    resolved = {r["first_fill_index"]: r for r in day_records if r.get("fill_count") == 1}
    fill_indices = {id(f): i for i, f in enumerate(fills)}
    by_day = defaultdict(list)
    for fill in fills:
        by_day[fill["timestamp"][:10]].append(fill)
    actions = defaultdict(list)
    for action in read(artifacts / "corporate_action_journal.json"):
        actions[action["processed_session"]].append(action)
    cash_journal = {r["date"]: r for r in read(artifacts / "cash_account_journal.json")}
    settlement = pd.to_datetime(cfg[prefix + "_settlement_dates"])
    held = defaultdict(float)
    pending_children = {}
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
        if pay is None and cfg[prefix + "_unknown_cash_claim_value"] == "zero":
            amount = 0.0
        cash += amount
        claims.append((pay, amount))

    timed = cfg.get('hk_dividend_contract') == 'timed_v1'
    timed_claims = {}
    dividend_marks = {(r['dividend_id'],r['date']):r for r in read(artifacts/'timed_dividend_journal.json')} if timed else {}
    mark_checks = 0

    def update_timed(identity, day):
        nonlocal cash, mark_checks
        claim = timed_claims[identity]
        if claim.get('settled'): return
        unit, released, phase = source_mark(claim['event'], day, cfg['hk_dividend_fx_observations'])
        amount = claim['quantity'] * unit
        native = dividend_marks[identity,day]
        assert abs(amount-native['amount_hkd'])<1e-7 and abs(unit-native['net_hkd_per_share'])<1e-10
        assert native['released']==released and native['phase']==phase
        cash += amount-claim['value']
        claims[claim['index']] = ('0001-01-01' if released else None, amount)
        claim.update(value=amount, settled=released)
        mark_checks += 1

    for ts, nav in equity.iterrows():
        day = str(ts.date())
        for identity in timed_claims:
            update_timed(identity, day)
        for action in actions[day]:
            if action.get('successor_processing_phase')=='close': continue
            symbol = action["symbol"]
            quantity = held[symbol]
            assert abs(quantity - action["held_size"]) < 1e-6
            if action["kind"] == "dividend":
                if timed:
                    identity = action['dividend_id']
                    assert identity not in timed_claims
                    timed_claims[identity] = {'event':action,'quantity':quantity,'value':0.,'index':len(claims)}
                    claims.append((None,0.))
                    update_timed(identity,day)
                else:
                    accrue(quantity * float(action["amount"]), action.get("pay_date"))
            elif action["kind"] == "split":
                held[symbol] *= float(action["ratio"])
                if action.get("fractional_size"):
                    held[symbol] -= action["fractional_size"]
                    accrue(action["fractional_size"] * action["modeled_fractional_price"] - action["modeled_fractional_fee"], due(day))
                    fees += action["modeled_fractional_fee"]
            elif action.get('us_stock_merger_cil_contract') or action.get('us_stock_distribution_cil_contract'):
                distribution=bool(action.get('us_stock_distribution_cil_contract'))
                if not distribution:held[symbol]=0
                entitlement=action['stock_distribution_entitlement' if distribution else 'stock_merger_entitlement']
                if distribution:assert entitlement['parent_retained'] and entitlement['parent_quantity_after']==quantity and held[symbol]==quantity
                exact=Fraction(int(quantity)*action['stock_ratio_numerator'],action['stock_ratio_denominator'])
                whole=exact.numerator//exact.denominator;fraction=exact-whole
                successor=action['child'];opening=float(data[successor].loc[ts,'open'])
                mark=float(fraction)*opening if cfg['us_unknown_cash_claim_value']=='gross' else 0.
                assert entitlement['whole_child_quantity']==whole and entitlement['fractional_share_equivalent']==float(fraction)
                assert entitlement['scenario_mark']==mark and entitlement['proxy_open_price']==opening
                assert entitlement['payment_date'] is None and entitlement['actual_cash_amount'] is None and entitlement['spendable_cash']==0
                if whole:
                    held[successor]+=whole
                    pending_children[successor]={'date':day,'quantity':whole}
                if fraction:
                    cash += mark
                    claims.append((None,mark))
            elif action.get('us_known_cash_merger_contract') or action.get('us_known_mixed_merger_cash_contract'):
                held[symbol] = 0
                known = quantity * action['amount']
                receipt = action['known_cash_entitlement']
                assert abs(receipt['principal_amount']-known)<1e-7
                assert receipt['payment_date'] is None and receipt['spendable_cash']==0
                cash += known
                claims.append((None,known))
                if action.get('us_known_mixed_merger_cash_contract'):
                    child_quantity=quantity*action['ratio']
                    held[action['child']]+=child_quantity
                    pending_children[action['child']]={'date':day,'quantity':child_quantity}
                    assert receipt['modeled_child_quantity']==child_quantity and receipt['child']==action['child']
            elif action.get('us_contingent_merger_contract'):
                held[symbol] = 0
                known = quantity * action['amount']
                units = quantity * action['right_units_per_share']
                right = units * action['right_scenario_mark']
                assert abs(action['contingent_entitlement']['cash_entitlement']-known)<1e-7
                assert action['contingent_entitlement']['right_quantity']==units
                cash += known + right
                claims.append((None,known)); claims.append((None,right))
            else:
                if action["kind"] == "merger":
                    held[symbol] = 0
                if action.get("child"):
                    held[action["child"]] += quantity * float(action["ratio"])
                    pending_children[action['child']] = {'date': day, 'quantity': quantity * float(action['ratio'])}
                if float(action.get("amount", 0)):
                    accrue(quantity * float(action["amount"]), action.get("pay_date"))
        used = defaultdict(float)
        for fill in by_day[day]:
            symbol, qty = fill["symbol"], fill["signed_quantity"]
            terminal = fill["reason"] == "end_of_backtest"
            action_fill = fill["reason"] == "modeled_delivered_share_sale"
            delivery = pending_children.get(symbol)
            if delivery and day > delivery['date'] and qty < 0 and abs(qty) <= delivery['quantity'] + 1e-8:
                # Partial liquidation of a delivered sleeve uses the native
                # reduction fill reason; its source is the prior action leg.
                action_fill = True
                delivery['quantity'] -= abs(qty)
            if not terminal and not action_fill:
                assert day_orders or day in cfg["rebalance_mask"]
                lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1
                assert abs(qty / lot - round(qty / lot)) < 1e-7
            price = float(data[symbol].loc[ts, "close" if terminal else "open"])
            rate = cfg["hk_all_in_fee_bps"] / 10000 if prefix == "hk" else cfg["us_commission"]
            minimum = cfg["hk_minimum_fee"] if prefix == "hk" else cfg["us_minimum_fee"]
            extra_fee = 0.
            reference = None
            if day_orders and fill["reason"].startswith("cash_day_"):
                record = resolved[fill_indices[id(fill)]]
                order = record["order"]
                assert order["symbol"] == symbol and pd.Timestamp(order["observed_at"]) < ts
                kind = order["kind"]
                bar = data[symbol].loc[ts]
                if kind in {"buy_limit", "sell_stop"}:
                    assert float(bar.low) <= order["price"]
                    price = min(float(bar.open), order["price"])
                elif kind == "sell_close":
                    price = float(bar.close)
                expected_price = price * (1 + math.copysign(cfg["slippage_" + prefix], qty))
                if kind == "buy_limit":
                    reference = expected_price
                    expected_price = min(expected_price, order["price"])
                    extra_fee = abs(qty) * (reference - expected_price)
                    assert 0 < qty <= order["quantity"] and expected_price <= order["price"]
                    observed = pd.Timestamp(order["observed_at"])
                    source = data[symbol].loc[observed]
                    assert source.mrl_candidate == 1 and order["price"] == source.mrl_limit
                    assert order["metadata"]["stop"] == source.mrl_stop and order["metadata"]["target"] == source.mrl_target
                assert abs(record["execution_price"] - expected_price) < 1e-10
            else:
                expected_price = price * (1 + math.copysign(cfg["slippage_" + prefix], qty))
            assert abs(expected_price - fill["execution_price"]) < 1e-7
            value = qty * fill["execution_price"]
            fee = max(abs(qty) * (reference if reference is not None else fill["execution_price"]) * rate, minimum) + extra_fee
            assert abs(fee - fill["fee"]) < 1e-6
            assert abs(abs(value) - fill["notional"]) < 1e-6
            if prefix == "hk":
                previous = data[symbol].index[data[symbol].index.get_loc(ts) - 1]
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
        for action in actions[day]:
            if action.get('successor_processing_phase')!='close': continue
            assert all(f['symbol'] not in {action['symbol'],action['child']} for f in by_day[day]), 'No related event-day fills permitted for close recognition'
            symbol=action['symbol']; quantity=held[symbol]
            assert quantity==int(quantity) and quantity>0 and abs(quantity-action['held_size'])<1e-7
            right=action['stock_successor_entitlement']
            assert right['whole_child_quantity']==right['parent_quantity']==quantity
            assert right['cash_created']==right['fractional_shares_created']==0
            assert right['stock_consideration_basis']=='non_election_default_1to1'
            assert not right['broker_delivery_certified']
            assert action['ratio']==1 and action['amount']==0 and action['child']=='PSKY.US'
            available=pd.Timestamp(action['completion_available_at'])
            assert available==pd.Timestamp(action['completion_published_at'])+pd.Timedelta(hours=1)
            local=available.tz_convert('America/New_York')
            assert local.strftime('%Y-%m-%d %H:%M')=='2025-08-07 09:48'
            assert available < pd.Timestamp(day+' 16:00',tz='America/New_York')
            held[symbol]=0.; held[action['child']]+=quantity
            pending_children[action['child']]={'date':day,'quantity':quantity}
        marks = sum(qty * float(data[symbol].loc[ts, "close"]) for symbol, qty in held.items() if qty > 1e-8)
        nav_errors.append(abs(cash + marks - nav.equity))
        gross.append(marks / nav.equity)
        if ts != equity.index[-1]:  # terminal journal precedes close-out fills
            journal = cash_journal[day]
            cash_errors += [abs(cash - journal["capital_including_claims"]),
                            abs(cash - unavailable(day) - journal["available_cash"])]
    assert max(nav_errors) < 1e-5 and max(cash_errors, default=0) < 1e-5
    assert all(abs(qty) < 1e-7 for qty in held.values())
    if timed: assert mark_checks == len(dividend_marks)
    right_file = artifacts/'contingent_merger_claims.json'
    rights = read(right_file) if right_file.exists() else []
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
        prior = equity.loc[equity.index < portion.index[0]]
        seed = float(prior.equity.iloc[-1]) if len(prior) else cfg["initial_cash"]
        path = np.r_[seed, portion.equity.to_numpy()]
        segments[name] = {"total_return": float(path[-1] / seed - 1),
                          "max_drawdown": float((path / np.maximum.accumulate(path) - 1).min())}
    return {
        **row, "complete": True, "final_value": float(values[-1]), "total_return": total,
        "calendar_cagr": float((1 + total) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1),
        "native_annual_return": annual, "max_drawdown": drawdown, "sharpe": sharpe,
        "fees": fees, "modeled_slippage": slippage, "two_sided_notional": notional,
        "average_gross_exposure": float(np.mean(gross)), "fill_count": len(fills), "equity_rows": len(equity),
        "day_order_resolved_fills_checked": len(resolved), "target_cells_checked": 0 if day_orders else int(targets.size), "max_target_error": target_error,
        "max_nav_error": max(nav_errors), "max_cash_error": max(cash_errors, default=0),
        "hk_max_capacity_fraction_of_limit": max_participation if prefix == "hk" else None,
        "average_closed_trade_holding_bars": float(metric.avg_holding_bars),
        "average_trade_timestamp_calendar_days": float(metric.avg_holding_calendar_days),
        "legacy_avg_holding_days_is_bars": float(metric.avg_holding_days), "segments": segments,
        "independent_oos": False, "deployment_qualified": False,
        "timed_dividend_marks_verified": mark_checks, "contingent_merger_claims": rights,
        "remaining_unknown_right_realization": bool(rights),
        "selection_sessions": len(selection_records),
        "elective_replacements": sum(r["elective_replacements"] for r in selection_records),
        "maximum_elective_replacements": max((r["elective_replacements"] for r in selection_records), default=0),
    }
