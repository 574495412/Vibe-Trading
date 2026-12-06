"""Restore Leo's native grid from venue-verified owned journals."""

from copy import copy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from time import time_ns
from typing import Any

import pandas as pd

from leo_grid_state import SIDE, SYMBOL, restore
from leo_partial_signal_engine import DEPTH, TICK, SignalEngine, round_to
from src.trading.connectors.binance.usdm_grid_journal import LEO_ACCOUNT_REQUIREMENTS, GridOrderRecord, UsdMGridJournal
from src.trading.connectors.binance.usdm_grid_startup import UsdMGridStartup


D = Decimal
ZERO = D(0)
ENTRY_PRECISION = D("0.00000001")


@dataclass(frozen=True)
class ResumedLeoGrid:
    engine: Any
    position: D
    entry_price: D
    working: tuple[GridOrderRecord, ...]
    retained_root_until_ms: int | None = None


@dataclass(frozen=True)
class _RootPhase:
    fallback: tuple[D, D] | None
    missing_quote_armed: bool
    retained_until_ms: int | None = None


def _passive_root_expiry(engine: SignalEngine, fallback: tuple[D, D], armed: bool, deadline: int) -> int:
    restored = copy(engine)
    restored.symbol = SYMBOL
    restored.root_fallback = fallback
    restored.missing_quote_armed = armed
    at = pd.Timestamp(deadline, unit="ms", tz="UTC")
    response = restored.select_hedge_tape_clock_orders({}, {"positions": {}}, at)
    request = response.get(SYMBOL, {}).get(SIDE, {}).get("primary")
    size, price = fallback
    if (not request or request.get("execution") is not None or request.get("delay_ms") != 0
            or type(request.get("ttl_ms")) is not int or request["ttl_ms"] <= 0
            or D(str(request["target_quantity"])) != size or D(str(request["limit_price"])) != round_to(price, D(TICK))):
        raise ValueError("The retained root requires an identical native passive limit")
    return deadline + request["ttl_ms"]


def record_leo_intent(journal: UsdMGridJournal, engine: SignalEngine, intent: dict[str, str], request: dict,
                      decision_ms: int, *, known_order_id: int | None = None,
                      replacement_minimum: D | None = None, runtime_expiry_ms: int | None = None,
                      continues_root: bool = False, entry_inventory: D | None = None) -> GridOrderRecord:
    """Persist the strategy's fallback before the associated aggressive root is sent."""
    phase = {"phase": "resting"}
    if request.get("execution") == "aggressive":
        if (intent["side"] != "BUY" or engine.depth or not engine.hybrid_root_pending or engine.root_fallback is None
                or engine.continuing_root or type(decision_ms) is not int or decision_ms <= 0):
            raise ValueError("An aggressive Leo root requires its original pending fallback decision")
        size, price = engine.root_fallback
        deadline = decision_ms + request["delay_ms"] + request["ttl_ms"]
        if (size != D(intent["quantity"]) or D(str(request["target_quantity"])) != size
                or D(str(request["limit_price"])) != D(intent["price"])
                or round_to(price, D(TICK)) != D(intent["price"]) or engine.root_limit != D(intent["price"])):
            raise ValueError("Leo wire intent does not agree with its original aggressive fallback")
        phase = {"phase": "aggressive_root", "target_size": str(size), "fallback_price": str(price),
                 "decision_ms": str(decision_ms), "fallback_ms": str(deadline),
                 "missing_quote_armed": "true" if engine.missing_quote_armed else "false"}
        if replacement_minimum is not None:
            if (intent.get("timeInForce") != "GTC" or not replacement_minimum.is_finite()
                    or replacement_minimum <= ZERO or size * D(intent["price"]) < replacement_minimum):
                raise ValueError("The demo root needs a valid GTC order and replacement minimum")
            expiry = _passive_root_expiry(engine, (size, price), engine.missing_quote_armed, deadline)
            phase.update(replacement_minimum=str(replacement_minimum), passive_expiry_ms=str(expiry))
    if runtime_expiry_ms is not None:
        if type(runtime_expiry_ms) is not int or runtime_expiry_ms <= decision_ms:
            raise ValueError("Runtime expiry must be after the native decision")
        phase.update(runtime_decision_ms=str(decision_ms), runtime_expiry_ms=str(runtime_expiry_ms))
        if entry_inventory is not None:
            if intent["side"] != "BUY" or not entry_inventory.is_finite() or entry_inventory < ZERO:
                raise ValueError("A staged Leo increase needs verified inventory")
            phase["runtime_entry_inventory"] = str(entry_inventory)
    if continues_root:
        if phase["phase"] != "resting" or intent["side"] != "BUY":
            raise ValueError("Only a passive buy can continue the native root")
        phase["continues_root"] = "true"
    quote_receipt = request.get("root_quote_receipt", {})
    phase.update({f"root_quote_{field}": value for field, value in quote_receipt.items()})
    return journal.record_intent(intent, known_order_id=known_order_id, strategy_state=phase)


def _pending_fallback(buy: GridOrderRecord, engine: SignalEngine, resume_at_ms: int | None) -> _RootPhase | None:
    context = buy.strategy_state or {}
    if context.get("phase") != "aggressive_root":
        return None
    try:
        decision, deadline = int(context["decision_ms"]), int(context["fallback_ms"])
        size, price = D(context["target_size"]), D(context["fallback_price"])
    except (KeyError, ValueError, InvalidOperation) as error:
        raise ValueError("The recorded Leo aggressive fallback is incomplete") from error
    received = time_ns() // 1_000_000 if resume_at_ms is None else resume_at_ms
    time_error = "The Leo aggressive root is outside its recorded fallback time window"
    if (type(received) is not int or received < decision
            or any(not decision <= fill.timestamp_ms <= received for fill in buy.fills)):
        raise ValueError(time_error)
    minute = pd.Timestamp(decision, unit="ms", tz="UTC").floor("min")
    clocks = engine.hedge_tape_decision_clocks(minute)
    armed = context.get("missing_quote_armed")
    if (not size.is_finite() or not price.is_finite() or size != D(buy.intent["quantity"])
            or round_to(price, D(TICK)) != D(buy.intent["price"]) or (decision, deadline) != tuple(clocks)[-2:]
            or armed not in ("true", "false")):
        raise ValueError("The recorded Leo fallback does not match the known order and strategy clock")
    if received < deadline:
        return _RootPhase((size, price), armed == "true")
    if "replacement_minimum" not in context:
        raise ValueError(time_error)
    try:
        minimum = D(context["replacement_minimum"])
        expiry = int(context["passive_expiry_ms"])
    except (KeyError, ValueError, InvalidOperation) as error:
        raise ValueError("The recorded Leo passive retention is incomplete") from error
    remaining = size - buy.executed
    if (buy.released or buy.status != "PARTIALLY_FILLED" or buy.broker_order_id is None or buy.intent.get("timeInForce") != "GTC"
            or not minimum.is_finite() or not ZERO < remaining * D(buy.intent["price"]) < minimum
            or not received < expiry):
        raise ValueError(time_error)
    if expiry != _passive_root_expiry(engine, (size, price), armed == "true", deadline):
        raise ValueError("The retained Leo root does not match the native passive deadline")
    return _RootPhase(None, False, expiry)


def resume_journal(journal: UsdMGridJournal, engine: SignalEngine, *, resume_at_ms: int | None = None) -> ResumedLeoGrid:
    """Start from one stable venue and journal snapshot, without replacing orders."""
    verified, orders = journal.startup_with_history(account_requirements=LEO_ACCOUNT_REQUIREMENTS)
    return resume_verified_grid(verified, orders, engine, resume_at_ms=resume_at_ms)


def resume_verified_grid(verified: UsdMGridStartup, orders: tuple[GridOrderRecord, ...], engine: SignalEngine,
                         *, resume_at_ms: int | None = None, repair_working_orders: bool = False) -> ResumedLeoGrid:
    if verified.symbol != "HYPEUSDT":
        raise ValueError("Leo grid recovery requires the HYPEUSDT perpetual")
    if engine.symbol not in (None, SYMBOL) or engine.depth or engine.root_price is not None:
        raise ValueError("Leo grid recovery requires a fresh strategy instance")
    pending = tuple(order for order in orders if not order.released)
    working = {order.intent["side"]: order for order in pending}
    if (len(working) != len(pending) or tuple(sorted(order.intent["newClientOrderId"] for order in pending)) != verified.open_client_order_ids
            or sum((order.reserved_reduction for order in pending), ZERO) != verified.reserved_reduction_quantity):
        raise ValueError("The verified working orders no longer match the journal snapshot")

    quantity, average = ZERO, ZERO
    campaign = []
    executions = sorted(((fill, order) for order in orders for fill in order.fills),
                        key=lambda pair: (pair[0].timestamp_ms, pair[0].trade_id))
    for fill, order in executions:
        if order.intent["side"] == "BUY":
            previous = quantity
            quantity += fill.quantity
            average = (average * previous + fill.quantity * fill.price) / quantity
            campaign.append((fill, order, "increase" if previous else "open"))
        else:
            quantity -= fill.quantity
            if quantity < ZERO:
                raise ValueError("The journal executions would over-reduce the long")
            if not quantity:
                average = ZERO
                campaign.clear()
    if quantity != verified.quantity or abs(average - verified.entry_price) > ENTRY_PRECISION:
        raise ValueError("Venue inventory or average entry does not match the journal executions")

    if not quantity:
        buy = working.get("BUY")
        if buy and buy.executed:
            raise ValueError("A flat grid has an active entry with fills from an earlier campaign")
        fallback = _pending_fallback(buy, engine, resume_at_ms) if buy else None
        engine.symbol = SYMBOL
        if buy:
            engine.root_limit = D(buy.intent["price"])
            engine.first_amount = engine.root_limit * D(buy.intent["quantity"])
        if fallback:
            engine.root_fallback, engine.missing_quote_armed = fallback.fallback, fallback.missing_quote_armed
            engine.hybrid_root_pending = True
        return ResumedLeoGrid(engine, quantity, average, pending)

    buys, receipts = [], {}
    root_broker = campaign[0][0].broker_order_id
    for rank, (fill, order, action) in enumerate(campaign, start=1):
        broker = fill.broker_order_id
        if (order.strategy_state or {}).get("continues_root") == "true":
            if len(receipts) != 1 or D(order.intent["price"]) != D(receipts[root_broker]["limit_price"]):
                raise ValueError("Passive continuation does not identify the same native root")
            buys.append({"action": action, "signed_quantity": str(fill.quantity), "tape_order_id": root_broker, "sequence": rank})
            continue
        buys.append({"action": action, "signed_quantity": str(fill.quantity), "tape_order_id": broker, "sequence": rank})
        # The journal inserts the owned intent before it can persist any fills for the order.
        receipts[broker] = {"limit_price": order.intent["price"], "target_quantity": order.intent["quantity"], "sequence": 0}
    native = restore(buys, receipts, sum((D(row["signed_quantity"]) for row in buys), ZERO))
    native.last_buy_order = campaign[-1][0].broker_order_id
    position = {"size": quantity, "entry_price": average}
    projected = native.orders_for_position(position, start_next=True)[SYMBOL][SIDE]
    sell = working.get("SELL")
    if not repair_working_orders and (sell is None or sell.reserved_reduction != quantity
            or D(sell.intent["price"]) != D(str(projected["resting_reduction"]["limit_price"]))):
        raise ValueError("Working Leo take-profit does not match the recovered campaign")
    buy = working.get("BUY")
    fallback = None
    if buy and buy.broker_order_id == native.last_buy_order:
        if not ZERO < buy.executed < D(buy.intent["quantity"]):
            raise ValueError("Current Leo grid buy must be partially filled")
        if native.depth == 1 and (buy.strategy_state or {}).get("continues_root") != "true":
            fallback = _pending_fallback(buy, engine, resume_at_ms)
            if fallback is None and any(not fill.maker for fill in buy.fills):
                raise ValueError("A partially filled aggressive root needs its recorded fallback phase")
    elif native.depth == DEPTH:
        if buy:
            raise ValueError("Leo grid has a buy beyond the maximum depth")
    elif not repair_working_orders and (buy is not None or not sell.executed):
        entry = projected["primary"]
        if (not buy or buy.executed or not entry or D(buy.intent["price"]) != D(str(entry["limit_price"]))
                or D(buy.intent["quantity"]) != D(str(entry["target_quantity"])) - quantity):
            raise ValueError("Working Leo grid entry does not match the recovered campaign")
    # A partial resting reduction can cancel the pending buy in the native book.
    engine.symbol = SYMBOL
    engine.root_limit, engine.root_price, engine.first_amount = native.root_limit, native.root_price, native.first_amount
    engine.depth, engine.last_buy_order = native.depth, native.last_buy_order
    if fallback:
        engine.root_fallback, engine.missing_quote_armed = fallback.fallback, fallback.missing_quote_armed
        engine.hybrid_root_pending = True
    return ResumedLeoGrid(engine, quantity, average, pending, fallback.retained_until_ms if fallback else None)
