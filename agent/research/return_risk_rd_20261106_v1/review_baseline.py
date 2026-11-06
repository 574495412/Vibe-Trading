"""Independent read-only review of baseline results; never imports baseline.py.

Usage: .venv/bin/python agent/research/return_risk_rd_20261106_v1/review_baseline.py \
  --results agent/research/return_risk_rd_20261106_v1/results_v1 \
  --output /tmp/vibe-review-001.json
Output must not exist. Network, credentials and running services are unused.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext, ROUND_FLOOR
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "factor_etf_combinations_20261105_v1"
D = lambda value: Decimal(str(value))


def read(path):
    with gzip.open(path, "rt") if str(path).endswith(".gz") else Path(path).open() as stream:
        return json.load(stream)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def independent_ema(prices, period):
    result = []
    alpha = D(2) / D(period + 1)
    for i, price in enumerate(prices):
        if i + 1 < period:
            result.append(D(0))
        elif i + 1 == period:
            result.append(sum(prices[:period]) / period)
        else:
            result.append(result[-1] + alpha * (price - result[-1]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    data = read(OLD / "data.json")
    summary = read(args.results / "summary.json")
    protocol = read(HERE / "baseline_protocol.json")
    run_receipt = read(args.results / "run_receipt.json")
    sell_from_proceeds = run_receipt.get("sell_fee_from_proceeds", False)
    assert run_receipt["protocol_sha256"] == sha(HERE / "baseline_protocol.json")
    implementation = HERE / ("baseline.py" if sell_from_proceeds else "baseline_v1.py")
    assert sha(implementation) == run_receipt["implementation_sha256"]
    signals = read(args.results / "signals.json")
    formation = read(args.results / "formation.json")
    clocks = read(OLD / "execution/clocks.json")
    dates = sorted(signals)
    with localcontext() as context:
        context.prec = 50
        closes = [D(data["prices"]["SPY"][d]["close"]) for d in dates]
        fast, slow = independent_ema(closes, 15), independent_ema(closes, 30)
        independent_signals = {d: {"fast": f, "slow": s, "ready": i >= 29} for i, (d, f, s) in enumerate(zip(dates, fast, slow))}
        arithmetic_error = max(abs(float(independent_signals[d][k]) - signals[d][k]) for d in dates for k in ("fast", "slow"))
        classification_disagreements = []
        for d in dates:
            for held in (False, True):
                def action(signal):
                    if not signal["ready"]:
                        return None
                    if not held and D(signal["fast"]) > D(signal["slow"]) * D("1.00015"):
                        return 1
                    if held and D(signal["fast"]) < D(signal["slow"]):
                        return 0
                    return None
                if action(independent_signals[d]) != action(signals[d]):
                    classification_disagreements.append([d, held])
        assert not classification_disagreements
        assert arithmetic_error < 1e-8
        risk_error = 0
        for d, row in formation.items():
            available = sorted(x for x in data["prices"]["MTUM"] if x <= d)[-64:]
            p = [float(data["prices"]["MTUM"][x]["close"]) for x in available]
            assert len(p) == 64 and available[-1] == d
            vol = statistics.stdev(p[i] / p[i-1] - 1 for i in range(1, 64)) * math.sqrt(252)
            risk_error = max(risk_error, abs(vol-row["risk"]["volatility"]))
            assert abs(min(1, .15/vol) - row["weights"]["MTUM_vol15_63"]["MTUM"]) < 1e-12
        assert risk_error < 1e-12
        checks = []
        for item in summary["accounts"]:
            path = args.results / (item["account"] + ".json.gz")
            account = read(path)
            cost = protocol["costs"][item["cost"]]
            rate, slip, minimum = D(cost["fee_bps"])/10000, D(cost["slippage_bps"])/10000, D(cost["minimum_fee"])
            initial = D(item["capital_usd"])
            cash, positions, claims = initial, {s: 0 for s in data["prices"]}, {}
            by_day, orders_by_day = defaultdict(list), defaultdict(list)
            for event in account["events"]:
                by_day[event["day"]].append(event)
            for order in account["orders"]:
                orders_by_day[order["day"]].append(order)
            prev, prior_nav, peak, max_dd, max_error = "2014-12-31", initial, initial, D(0), D(0)
            sell_cash_limited, checked_orders = [], 0
            for row in account["curve"]:
                day = row["date"]
                orders = orders_by_day[day]
                if item["name"] == "lean_ema15_30":
                    state = independent_signals.get(prev)
                    weight = None
                    if state and state["ready"]:
                        if positions["SPY"] == 0 and state["fast"] > state["slow"]*D("1.00015"):
                            weight = 1
                        elif positions["SPY"] > 0 and state["fast"] < state["slow"]:
                            weight = 0
                    weights = None if weight is None else {"SPY": weight}
                else:
                    weights = formation[prev]["weights"][item["name"]] if prev in formation else None
                expected_orders = []
                if weights is not None:
                    for symbol in sorted(positions):
                        desired = int((D(weights.get(symbol, 0))*prior_nav/D(data["prices"][symbol][prev]["close"])).to_integral_value(rounding=ROUND_FLOOR))
                        delta = desired-positions[symbol]
                        if delta:
                            expected_orders.append((1 if delta > 0 else -1, symbol, desired, abs(delta)))
                    expected_orders.sort()
                assert len(orders) == len(expected_orders), (item["account"], day, "order count")
                for order, expected in zip(orders, expected_orders):
                    side,symbol,desired,requested = expected
                    assert (order["side"], order["symbol"], order["desired"], order["requested"]) == expected
                    assert order["decision_day"] == prev and D(order["prior_nav"]) == prior_nav
                    checked_orders += 1
                # Verify even zero-fill orders using execution cash, independently of
                # the emitted fill stream. Sell proceeds never finance same-open buys.
                execution_cash = cash + sum(D(e["amount"]) for e in by_day[day] if e["kind"] == "release" and e["phase"] == "open")
                for order in orders:
                    symbol, side = order["symbol"], order["side"]
                    capacity = int(D(data["prices"][symbol][prev]["volume"])*D(".001")) if D(data["prices"][symbol][day]["volume"]) > 0 else 0
                    price = D(data["prices"][symbol][day]["open"])*(1+side*slip)
                    upper = min(order["requested"],capacity)
                    if side == -1 and sell_from_proceeds:
                        feasible = upper if upper*price >= max(minimum,upper*price*rate) else 0
                    else:
                        low, high = 0, upper
                        while low < high:
                            middle = (low+high+1)//2
                            required = max(minimum,middle*price*rate)+(middle*price if side==1 else 0)
                            if required <= execution_cash:
                                low=middle
                            else:
                                high=middle-1
                        feasible = low
                    assert order["filled"] == feasible and order["capacity"] == capacity and D(order["price"]) == price
                    if feasible:
                        fee = max(minimum,feasible*price*rate)
                        if side == 1:
                            execution_cash -= feasible*price+fee
                        elif not sell_from_proceeds:
                            execution_cash -= fee
                filled_orders = {(o["symbol"],o["side"]):o for o in orders if o["filled"]}
                pre_positions = dict(positions)
                seen_dividends = set()
                for event in by_day[day]:
                    kind = event["kind"]
                    if kind == "release":
                        claim = claims.pop(event["id"])
                        assert claim["due"] is not None
                        assert claim["due"] < day if event["phase"] == "open" else claim["due"] <= day
                        assert D(event["amount"]) == claim["amount"]
                        cash += claim["amount"]
                    elif kind == "dividend":
                        symbol = event["symbol"]
                        source = data["dividends"][symbol][day]
                        amount = D(source["amount"])*D(".7")*pre_positions[symbol]
                        assert D(event["amount"]) == amount and event["quantity"] == pre_positions[symbol]
                        assert event["due"] == clocks["payments"][symbol+":"+day]
                        claims[event["id"]] = {"amount":amount,"due":event["due"]}
                        seen_dividends.add(symbol)
                    elif kind == "fill":
                        symbol, side, q = event["symbol"], event["side"], event["quantity"]
                        order = filled_orders.pop((symbol,side))
                        assert q == order["filled"] and q > 0 and isinstance(q,int)
                        capacity = int(D(data["prices"][symbol][prev]["volume"])*D(".001")) if D(data["prices"][symbol][day]["volume"]) > 0 else 0
                        price = D(data["prices"][symbol][day]["open"])*(1+side*slip)
                        assert capacity == order["capacity"] and D(event["price"]) == price
                        upper = min(order["requested"],capacity)
                        low, high = 0, upper
                        while low < high:
                            middle = (low+high+1)//2
                            required = max(minimum,middle*price*rate)+(middle*price if side==1 else 0)
                            if required <= cash:
                                low=middle
                            else:
                                high=middle-1
                        assert q == (upper if side == -1 and sell_from_proceeds else low), (item["account"],day,"affordable quantity")
                        fee = max(minimum,q*price*rate)
                        assert fee == D(event["fee"])
                        if side == -1 and q < upper:
                            sell_cash_limited.append({"day":day,"requested":order["requested"],"filled":q})
                        if side == 1 or not sell_from_proceeds:
                            cash -= fee
                        if side == 1:
                            cash -= q*price
                            assert event["due"] is None
                        else:
                            assert event["due"] == clocks["settlements"][day]
                            claims[symbol+":sale:"+day] = {"amount":q*price-fee if sell_from_proceeds else q*price,"due":event["due"]}
                        positions[symbol] += side*q
                        assert cash >= 0 and positions[symbol] >= 0
                assert not filled_orders
                assert seen_dividends == {s for s in positions if day in data["dividends"][s]}
                assert all(c["due"] is None or c["due"] > day for c in claims.values())
                assert positions == row["positions"]
                assert set(claims) == set(row["receivables"])
                for key,claim in claims.items():
                    assert claim["amount"] == D(row["receivables"][key]["amount"]) and claim["due"] == row["receivables"][key]["due"]
                nav = cash+sum(q*D(data["prices"][s][day]["close"]) for s,q in positions.items())+sum(c["amount"] for c in claims.values())
                error = max(abs(nav-D(row["nav"])),abs(cash-D(row["cash"])))
                max_error = max(max_error,error)
                assert error < D("1e-20")
                peak=max(peak,nav);max_dd=max(max_dd,1-nav/peak)
                prev,prior_nav=day,nav
            years=((date.fromisoformat(account["curve"][-1]["date"])-date.fromisoformat(account["curve"][0]["date"])).days+1)/365.2425
            assert abs(float(nav/initial-1)-item["return"])<1e-12
            assert abs(float(nav/initial)**(1/years)-1-item["cagr"])<1e-12
            assert abs(float(max_dd)-item["max_close_drawdown"])<1e-12
            prior_block_nav = initial
            for label,start,end in protocol["blocks"]:
                end_nav = D([r["nav"] for r in account["curve"] if start <= r["date"] <= end][-1])
                assert abs(float(end_nav/prior_block_nav-1)-item["block_returns"][label])<1e-12
                prior_block_nav=end_nav
            archived_parity = None
            if not sell_from_proceeds and item["capital_usd"]==100000 and item["name"] in ("SPY_monthly","QQQ_monthly","QUAL_monthly","MTUM_monthly","quality_momentum"):
                old_cost="base" if item["cost"]=="standard" else "double"
                archived = read(OLD/"execution"/(old_cost+"__"+item["name"])/"account.json")
                assert all(account[k]==archived[k] for k in ("curve","events","last_hash"))
                assert len(account["orders"]) == len(archived["orders"])
                for new_order, old_order in zip(account["orders"], archived["orders"]):
                    assert all(new_order[k] == old_order[k] for k in new_order if k != "weight")
                    assert D(new_order["weight"]) == D(old_order["weight"])
                archived_parity=True
            # Include zero-fill sell attempts, which do not emit fill events.
            cash_limited_sells=[o for o in account["orders"] if o["side"]==-1 and o["filled"]<min(o["requested"],o["capacity"])]
            checks.append({"account":item["account"],"rows":len(account["curve"]),"orders_checked":checked_orders,"max_nav_error_usd":str(max_error),"archived_100k_financial_and_order_semantic_parity":archived_parity,"cash_limited_sell_attempts":len(cash_limited_sells),"source_account_sha256":sha(path)})
    result={"status":"PASS","sell_fee_from_proceeds":sell_from_proceeds,"reviewed_at_utc":datetime.now(timezone.utc).isoformat(),"review_code_sha256":sha(__file__),"baseline_run_code_sha256":read(args.results/"run_receipt.json")["implementation_sha256"],"protocol_sha256":sha(HERE/"baseline_protocol.json"),"summary_sha256":sha(args.results/"summary.json"),"independence":"Does not import baseline.py or its verifier; Decimal EMA; statistics.stdev; actual holding/order reconstruction; binary-search affordability; event/claim replay; actual archived 100k controls.","ema_max_absolute_float_vs_decimal_error":arithmetic_error,"ema_action_disagreements":classification_disagreements,"risk_volatility_max_error":risk_error,"accounts":checks,"total_rows":sum(c["rows"] for c in checks),"total_orders":sum(c["orders_checked"] for c in checks),"limitations":["No LEAN runtime/broker equivalence; original mode inherits sell fee prefunding, sensitivity deducts sell fee from same-settlement sale proceeds.","Settlement/payment clocks are sealed source inputs, not independently reconstructed calendars.","Archived SPY/QQQ order weight strings are 1.0 versus new 1; compare Decimal meaning while other order fields/curves/events/hash are exact.","Historical data/source economic authenticity is not re-certified by arithmetic checks."]}
    with args.output.open("x") as stream:
        json.dump(result,stream,indent=2,sort_keys=True);stream.write("\n")
    print(json.dumps({"status":result["status"],"rows":result["total_rows"],"orders":result["total_orders"],"ema_error":arithmetic_error,"vol_error":risk_error,"output":str(args.output)}))


if __name__ == "__main__":
    main()
