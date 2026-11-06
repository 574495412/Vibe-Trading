"""QUAL/MTUM monthly paper execution with an isolated USD allocation ledger.

The broker's simulated cross-currency financing is explicitly authorized. The
strategy cannot spend the rest of the shared account or sell unrelated shares.
Public source packs retain the original month-end signal and split checks;
actual broker limits, fills and charges replace modeled execution prices.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN
import hashlib
import json
from pathlib import Path

from .longbridge_paper_execution import PaperExecution, TERMINAL
from .longbridge_paper_runtime import SYMBOLS, save, stamp

D = Decimal
SOURCE = Path(__file__).resolve().parents[2] / "research" / "etf_return_priority_validation_20261105_v1"
CALENDAR_HASH = "7dafd46c10c284beeca492cded3a0b8715ec134f59187074d419a79f9cd724b3"


def read(path):
    return json.loads(Path(path).read_text())


def instant(value):
    return datetime.fromisoformat(value)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def initial_ledger(capital="10000"):
    return {"capital_usd": capital, "cash": capital, "positions": {s: "0" for s in SYMBOLS},
            "orders": {}, "created_at_utc": stamp(), "targets": {}, "cash_flows": [], "peak_nav": capital}


def account_from_orders(orders, calendar, now, capital="10000"):
    cash = D(capital)
    positions = {s: D(0) for s in SYMBOLS}
    reserve = D(0)
    unsettled = D(0)
    for name, entry in sorted(orders.items()):
        o = entry["detail"]
        qty = D(o["executed_quantity"])
        price = D(o["executed_price"]) if qty else D(0)
        fee = D(o["charge_total"])
        if fee and o["charge_currency"] != "USD":
            raise ValueError("NON_USD_FEE_REQUIRES_FX_RECONCILIATION")
        symbol = entry["symbol"]
        buy = entry["side"] == "Buy"
        positions[symbol] += qty if buy else -qty
        if buy:
            cash -= qty * price + fee
        elif qty:
            day = entry["execution_session"]
            settle = calendar[day]["settlement_session"]
            amount = qty * price - fee
            if now >= instant(calendar[settle]["close"]):
                cash += amount
            else:
                unsettled += amount
        if buy and o["status"].split(".")[-1] not in TERMINAL:
            remaining = D(entry["quantity"]) - qty
            reserve += remaining * D(entry["price"]) + max(D(10), remaining * D(entry["price"]) * D(".006"))
    if cash < 0 or any(v < 0 for v in positions.values()):
        raise ValueError("ISOLATED_CAPITAL_OR_LONG_ONLY_BREACH")
    return cash, reserve, unsettled, positions


def monthly_slot(calendar, now):
    days = sorted(calendar)
    for day, following in zip(days, days[1:]):
        if day >= "2026-11-30" and day[:7] != following[:7]:
            if instant(calendar[day]["close"]) + timedelta(minutes=5) <= now <= instant(calendar[following]["close"]):
                return day, following
    return None


def verified_pack(day):
    pointer = SOURCE / "paper_runtime" / "sessions" / (day + ".json")
    if not pointer.exists():
        return None
    receipt = read(pointer)
    if digest(receipt["pack_path"]) != receipt["pack_sha256"]:
        raise ValueError("SOURCE_PACK_HASH_MISMATCH")
    pack = read(receipt["pack_path"])
    if pack["session"] != day or not all(digest(p) == h for p, h in pack["source_paths"].items()):
        raise ValueError("SOURCE_PACK_INVALID")
    return pack, receipt["pack_sha256"]


def initial_entry_slot(calendar, now, release):
    """An explicitly released one-time entry; monthly policy stays unchanged."""
    entry = release.get('initial_entry')
    if not entry or entry.get('enabled') is not True:
        return None
    decision, session = entry['decision_session'], entry['execution_session']
    days = sorted(calendar)
    if decision not in days or days.index(decision) + 1 >= len(days) or days[days.index(decision) + 1] != session:
        raise ValueError('INITIAL_ENTRY_NOT_NEXT_SESSION')
    authorized = instant(entry['authorized_at_utc'])
    if not instant(calendar[decision]['close']) + timedelta(minutes=5) <= authorized < instant(calendar[session]['open']):
        raise ValueError('INITIAL_ENTRY_AUTHORIZATION_OUTSIDE_PREOPEN')
    if now < authorized:
        raise ValueError('INITIAL_ENTRY_FUTURE_AUTHORIZATION')
    return decision, session


def strategy_step(credentials, root, snapshot):
    root = Path(root)
    now = datetime.now(timezone.utc)
    if digest(SOURCE / "paper_calendar.json") != CALENDAR_HASH:
        raise ValueError("CALENDAR_CHANGED")
    calendar = read(SOURCE / "paper_calendar.json")
    if now >= instant(calendar[sorted(calendar)[-2]]["close"]):
        raise ValueError("CALENDAR_RENEWAL_REQUIRED")
    proof = read(root / "diagnostic" / "receipt.json")
    if not proof.get("passed") or not proof.get("buy_fills") or not proof.get("sell_fills"):
        raise ValueError("PAPER_EXECUTION_VALIDATION_REQUIRED")
    path = root / "strategy_ledger.json"
    ledger = read(path) if path.exists() else initial_ledger()
    if ledger["capital_usd"] != "10000":
        raise ValueError("CAPITAL_CONTRACT_MISMATCH")
    engine = None

    def execution():
        nonlocal engine
        if engine is None:
            engine = PaperExecution(credentials, root / "strategy_orders")
        return engine

    # Import intents written immediately before a crash. Never resubmit them.
    directory = root / "strategy_orders"
    if directory.exists():
        for item in sorted(directory.glob("*.json")):
            ledger["orders"][item.stem] = execution().reconcile(item.stem)
    cash, reserved, unsettled, positions = account_from_orders(ledger["orders"], calendar, now)
    owned_ids = {entry['order_id'] for entry in ledger['orders'].values()}
    if any(order['symbol'] in SYMBOLS and order['status'].split('.')[-1] not in TERMINAL
           and order['order_id'] not in owned_ids for order in snapshot['broker_orders']):
        raise ValueError('UNOWNED_OPEN_ORDER_RECONCILIATION_REQUIRED')
    broker_positions = {p["symbol"]: D(p["quantity"]) for p in snapshot["existing_positions"]}
    if any(broker_positions.get(s, D(0)) != positions[s] for s in SYMBOLS):
        raise ValueError("BROKER_POSITION_RECONCILIATION_REQUIRED")
    # Dividends, financing charges and manual cash flows must be independently
    # attributed before they can fund new trades. Never infer them from shared NAV.
    if ledger["orders"]:
        for symbol in SYMBOLS:
            flows = execution().trade.cash_flow(start_at=instant(ledger["created_at_utc"]), end_at=now,
                                               symbol=symbol, page=1, size=1000)
            for flow in flows:
                name = str(flow.transaction_flow_name).lower()
                if any(word in name for word in ("dividend", "interest", "distribution", "股息", "利息", "派息")):
                    raise ValueError("CORPORATE_CASH_OR_FINANCING_CHARGE_RECONCILIATION_REQUIRED")
    prices = {s: D(snapshot["indicative_prices"][s]) for s in SYMBOLS}
    nav = cash + unsettled + sum(positions[s] * prices[s] for s in SYMBOLS)
    peak = max(D(ledger["peak_nav"]), nav)
    ledger.update(cash=str(cash), reserved_cash=str(reserved), unsettled_cash=str(unsettled),
                  positions={s: str(q) for s, q in positions.items()}, indicative_nav=str(nav),
                  peak_nav=str(peak), indicative_drawdown=str(1 - nav / peak), updated_at_utc=stamp())
    state = "WAIT_MONTH_END"
    slot = monthly_slot(calendar, now)
    release_path = root / 'execution_release.json'
    initial = initial_entry_slot(calendar, now, read(release_path)) if release_path.exists() else None
    initial_active = initial is not None and now <= instant(calendar[initial[1]]['close'])
    if initial_active:
        slot = initial
    elif initial and not ledger['orders']:
        state = 'INITIAL_ENTRY_MISSED_REVIEW_REQUIRED'
    if slot:
        decision, session = slot
        opening, closing = instant(calendar[session]["open"]), instant(calendar[session]["close"])
        if decision not in ledger["targets"]:
            if now >= opening:
                state = "MISSED_DECISION_NO_BACKFILL"
            else:
                data = verified_pack(decision)
                if data is None:
                    state = "WAIT_VERIFIED_MONTH_END_SOURCE"
                else:
                    pack, pack_hash = data
                    if instant(pack.get('captured_at_utc', now.isoformat())) > now:
                        raise ValueError('SOURCE_CAPTURE_FROM_FUTURE')
                    marks = {s: D(pack["bars"][s.split('.')[0]][decision]["close"]) for s in SYMBOLS}
                    signal_nav = cash + unsettled + sum(positions[s] * marks[s] for s in SYMBOLS)
                    target = {s: str((signal_nav * D('.5') / marks[s]).to_integral_value(rounding=ROUND_DOWN)) for s in SYMBOLS}
                    ledger["targets"][decision] = {"created_at_utc": stamp(), "source_sha256": pack_hash,
                        "execute_session": session, "quantities": target,
                        "decision_prices": {s:str(p) for s,p in marks.items()},
                        "capacity": {s: int(D(pack["bars"][s.split('.')[0]][decision]["volume"]) * D('.001')) for s in SYMBOLS},
                        "source_session": decision}
                    ledger['targets'][decision]['origin'] = 'USER_AUTHORIZED_INITIAL_ENTRY' if initial_active else 'MONTH_END'
                    save(path, ledger)
                    state = "TARGET_READY_WAIT_NEXT_OPEN"
        target = ledger["targets"].get(decision)
        if target:
            if now < opening:
                state = "INITIAL_TARGET_READY_WAIT_OPEN" if initial_active else "TARGET_READY_WAIT_NEXT_OPEN"
            elif opening <= now < opening + timedelta(minutes=5):
                state = "EXECUTING_MONTHLY_TARGET"
                for side in ("Sell", "Buy"):
                    for symbol in SYMBOLS:
                        name = session + "_" + side + "_" + symbol
                        if name in ledger["orders"] or (directory / (name + ".json")).exists():
                            continue
                        wanted = D(target["quantities"][symbol]) - positions[symbol]
                        if (wanted <= 0 and side == "Buy") or (wanted >= 0 and side == "Sell"):
                            continue
                        qty = min(abs(wanted), D(target["capacity"][symbol]))
                        broker = execution()
                        quotes = broker.quote.quote([symbol])
                        if len(quotes) != 1 or abs((now - quotes[0].timestamp.astimezone(timezone.utc)).total_seconds()) > 90:
                            raise ValueError("STALE_EXECUTION_QUOTE")
                        if quotes[0].volume <= 0:
                            raise ValueError("NO_CURRENT_SESSION_VOLUME")
                        ratio = D(str(quotes[0].last_done)) / D(target['decision_prices'][symbol])
                        if not D('.5') <= ratio <= D('2'):
                            raise ValueError('PRICE_UNIT_OR_LARGE_GAP_REQUIRES_REVIEW')
                        depth = broker.quote.depth(symbol)
                        best = depth.asks[0].price if side == "Buy" else depth.bids[0].price
                        limit = (best * (D('1.001') if side == "Buy" else D('.999'))).quantize(D('.01'))
                        available = cash - reserved
                        if side == "Buy":
                            qty = min(qty, max(D(0), ((available - D(10)) / (limit * D('1.006'))).to_integral_value(rounding=ROUND_DOWN)))
                        if qty < 1:
                            continue
                        budget = min(D(10000), available) if side == "Buy" else min(D(10000), qty * limit * D('1.01') + 10)
                        entry = broker.submit(name, symbol, side, qty, budget,
                                              owned_quantity=positions[symbol], limit_price=limit,
                                              execution_session=session)
                        ledger["orders"][name] = entry
                        save(path, ledger)
                        cash, reserved, unsettled, positions = account_from_orders(ledger["orders"], calendar, now)
            elif now < closing:
                state = "EXECUTION_WINDOW_CLOSED_RECONCILING"
    ledger["state"] = state
    cash, reserved, unsettled, positions = account_from_orders(ledger["orders"], calendar, now)
    ledger.update(cash=str(cash), reserved_cash=str(reserved), unsettled_cash=str(unsettled),
                  positions={s:str(q) for s,q in positions.items()},
                  indicative_nav=str(cash + unsettled + sum(positions[s] * prices[s] for s in SYMBOLS)))
    save(path, ledger)
    open_count = sum(e["detail"]["status"].split('.')[-1] not in TERMINAL for e in ledger["orders"].values())
    return {"state": state, "orders_enabled": True, "execution_active": True,
            "funding_mode": "USER_AUTHORIZED_PAPER_HKD_COLLATERAL_USD_TRADES",
            "execution_validation": "BROKER_PAPER_ROUND_TRIP_AND_RESTART_PASSED",
            "strategy_orders": len(ledger["orders"]), "strategy_open_orders": open_count,
            "strategy_fill_quantity": str(sum(D(e["detail"]["executed_quantity"]) for e in ledger["orders"].values())),
            "strategy_positions": ledger["positions"], "strategy_cash_usd": ledger["cash"],
            "indicative_nav_usd": ledger["indicative_nav"],
            "strategy_return": None, "performance_status": "BROKER_FILLS_ONLY_FINANCING_AND_CORPORATE_CASH_REQUIRE_ATTRIBUTION",
            "drawdown35_alert": D(ledger["indicative_drawdown"]) > D('.35')}
