"""Translate native Leo orders into durable Binance USD-M intents."""

from copy import copy
from dataclasses import dataclass, replace
from decimal import Decimal

from leo_grid_state import SIDE, SYMBOL as NATIVE_POSITION_SYMBOL
from leo_binance_order_preflight import NATIVE_SYMBOL, SYMBOL, leo_client_order_id, order_fields
from leo_grid_journal_resume import ENTRY_PRECISION, LEO_ACCOUNT_REQUIREMENTS, _pending_fallback, record_leo_intent
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_grid_journal import GridOrderRecord, UsdMGridJournal
from src.trading.connectors.binance.usdm_grid_startup import UsdMGridStartup


@dataclass(frozen=True)
class ExpiredDemoRoot:
    terminal_order: GridOrderRecord
    position: UsdMGridStartup
    working_reduction: GridOrderRecord | None
    orders: dict


def stage_demo_intent(
    journal: UsdMGridJournal,
    engine,
    request: dict,
    position: UsdMGridStartup,
    filters: dict,
    *,
    role: str,
    decision_ms: int,
    order_sequence: int,
    namespace: str,
    runtime_expiry_ms: int | None = None,
    continues_root: bool = False,
) -> GridOrderRecord:
    """Persist quantity, price and the original strategy phase before dispatch."""
    if journal.symbol != SYMBOL or position.symbol != SYMBOL:
        raise ValueError("Leo requires the HYPEUSDT perpetual")
    execution = request.get("execution")
    if role == "primary" and execution in {None, "aggressive"}:
        quantity = Decimal(str(request["target_quantity"])) - position.quantity
        side, order_role = "buy", None
    elif role == "resting_reduction" and execution is None:
        quantity = Decimal(str(request["reduce_quantity"]))
        side, order_role = "sell", role
    else:
        raise ValueError("Unexpected native Leo order role or execution")
    if not quantity.is_finite() or quantity <= 0:
        raise ValueError("Native order has no remaining quantity")
    fields, _ = order_fields(
        {"symbol": NATIVE_SYMBOL, "position_side": "LONG", "side": side, "order_role": order_role,
         "limit_price": request["limit_price"], "quantity": quantity, "tape_order_id": order_sequence},
        filters,
        namespace,
        position_mode="one_way",
        position=position.quantity,
        reserved=position.reserved_reduction_quantity,
    )
    fields["timeInForce"] = "GTC" if execution == "aggressive" else "GTX"
    minimum = Decimal(filters["MIN_NOTIONAL"]["notional"]) if execution == "aggressive" else None
    return record_leo_intent(journal, engine, fields, request, decision_ms, replacement_minimum=minimum,
                             runtime_expiry_ms=runtime_expiry_ms, continues_root=continues_root,
                             entry_inventory=position.quantity if side == "buy" else None)


def finish_retained_demo_root(
    journal: UsdMGridJournal, engine, client_id: str, *, at_ms: int, staged_client_id: str | None = None,
) -> ExpiredDemoRoot:
    """End one expired GTC root and hand the reconciled position to the native grid."""
    if journal.symbol != SYMBOL or engine.symbol not in (None, NATIVE_POSITION_SYMBOL) or engine.depth:
        raise ValueError("Leo root expiry requires a fresh HYPEUSDT strategy")
    intent = journal.order(client_id)
    saved = intent.strategy_state or {}
    if saved.get("phase") != "aggressive_root" or intent.intent["side"] != "BUY" or "passive_expiry_ms" not in saved:
        raise ValueError("Leo root expiry requires a retained aggressive entry intent")
    expiry = int(saved["passive_expiry_ms"])
    if type(at_ms) is not int or at_ms < expiry:
        raise ValueError("The retained Leo root has not reached its passive deadline")
    # Recover the last retained state even when a trade has already crossed the deadline.
    observed = replace(intent, released=False, status="PARTIALLY_FILLED",
                       fills=tuple(fill for fill in intent.fills if fill.timestamp_ms < expiry))
    phase = _pending_fallback(observed, engine, expiry - 1)
    if phase is None or phase.retained_until_ms != expiry:
        raise ValueError("Leo root expiry requires the original working small remainder")

    journal.cancel_limit(client_id, requested_at_ms=at_ms)
    journal.recover_pending_orders(cancellation_only=True)
    verified, orders = journal.startup_with_history(account_requirements=LEO_ACCOUNT_REQUIREMENTS,
                                                     staged_client_id=staged_client_id)
    orders = tuple(order for order in orders if order.intent["newClientOrderId"] != staged_client_id)
    terminal = next(order for order in orders if order.intent["newClientOrderId"] == client_id)
    if (not terminal.released or terminal.broker_order_id != intent.broker_order_id
            or terminal.status not in {"CANCELED", "FILLED"}
            or (terminal.status == "CANCELED" and not expiry <= (terminal.cancel_requested_at_ms or 0) <= at_ms)
            or any(fill.timestamp_ms > at_ms for fill in terminal.fills)):
        raise UsdMObservationError("Leo expiry requires a confirmed terminal order and audited final fills")
    if any(not order.released and order.intent["side"] == "BUY" for order in orders):
        raise UsdMObservationError("A Leo entry is already reserved after the root deadline")

    fills = sorted(terminal.fills, key=lambda fill: (fill.timestamp_ms, fill.trade_id))
    first = (fills[0].timestamp_ms, fills[0].trade_id)
    if (verified.quantity != terminal.executed or any(
            (fill.timestamp_ms, fill.trade_id) >= first for order in orders
            if order.intent["newClientOrderId"] != client_id for fill in order.fills)):
        raise UsdMObservationError("Another execution changed the original Leo root campaign")
    average = sum(fill.quantity * fill.price for fill in fills) / verified.quantity
    if abs(average - verified.entry_price) > ENTRY_PRECISION:
        raise UsdMObservationError("Leo expiry fill average differs from the verified position")

    working_reduction = next((order for order in orders if not order.released and order.intent["side"] == "SELL"), None)
    reduction = working_reduction
    if reduction is None:
        # The handoff can restart after cancelling the undersized take-profit.
        reduction = next((order for order in reversed(orders) if order.intent["side"] == "SELL"
                          and order.released and order.status == "CANCELED"
                          and expiry <= (order.cancel_requested_at_ms or 0) <= at_ms), None)
    if reduction is None or reduction.executed:
        raise UsdMObservationError("Leo expiry requires an auditable unfilled reduction")
    old_target = Decimal(reduction.intent["quantity"])
    old_quantity, old_cost = Decimal(0), Decimal(0)
    for fill in fills:
        old_quantity += fill.quantity
        old_cost += fill.quantity * fill.price
        if old_quantity >= old_target:
            break
    if old_quantity != old_target or (working_reduction is None and old_quantity >= verified.quantity):
        raise UsdMObservationError("The working reduction does not cover a known fill prefix")

    engine.symbol = NATIVE_POSITION_SYMBOL
    engine.root_price = engine.root_limit = Decimal(terminal.intent["price"])
    engine.first_amount = engine.root_limit * Decimal(terminal.intent["quantity"])
    engine.depth, engine.last_buy_order = 1, terminal.broker_order_id
    old_position = {"size": old_quantity, "entry_price": old_cost / old_quantity}
    original = engine.orders_for_position(old_position, start_next=False)[NATIVE_POSITION_SYMBOL][SIDE]["resting_reduction"]
    if Decimal(str(original["limit_price"])) != Decimal(reduction.intent["price"]):
        raise UsdMObservationError("The working reduction price differs from the native fill prefix")
    position = {"size": verified.quantity, "entry_price": average}
    desired = engine.orders_for_position(position, start_next=True)[NATIVE_POSITION_SYMBOL][SIDE]
    # An intervening fill can leave the old take-profit undersized. Complete protection before exposing another entry.
    followup = {"resting_reduction": desired["resting_reduction"]} if old_quantity < verified.quantity else {"primary": desired["primary"]}
    return ExpiredDemoRoot(terminal, verified, working_reduction, followup)


def advance_retained_demo_root(
    journal: UsdMGridJournal, engine, client_id: str, filters: dict, *, at_ms: int,
    record_runtime_expiry: bool = False,
) -> GridOrderRecord:
    """Advance one retained-root handoff step with a stable ID for each successor."""
    root = journal.order(client_id)
    expiry = (root.strategy_state or {}).get("passive_expiry_ms")
    if expiry is None or type(at_ms) is not int or at_ms < int(expiry):
        raise ValueError("The retained Leo root has not reached its passive deadline")
    namespace = f"{client_id}:retained-root"
    roles = {"resting_reduction": 0, "primary": 1}
    entry_id = leo_client_order_id(namespace, roles["primary"])
    reduction_id = leo_client_order_id(namespace, roles["resting_reduction"])
    entry, reduction = journal.find_order(entry_id), journal.find_order(reduction_id)
    if entry is not None and entry.status != "UNKNOWN":
        return journal.reconcile(entry_id)
    if reduction is not None and reduction.status != "UNKNOWN":
        reduction = journal.reconcile(reduction_id)
        if reduction.status == "SUBMITTING":
            return reduction
        if reduction.status != "NEW":
            raise UsdMObservationError("The replacement reduction is no longer a working unfilled order")
    staged = entry if entry is not None else reduction
    staged_id = staged.intent["newClientOrderId"] if staged is not None and staged.status == "UNKNOWN" else None
    handoff = finish_retained_demo_root(journal, copy(engine), client_id, at_ms=at_ms, staged_client_id=staged_id)
    role, = handoff.orders
    desired_id = leo_client_order_id(namespace, roles[role])
    if staged_id is not None and staged_id != desired_id:
        raise UsdMObservationError("The staged Leo successor no longer matches the verified handoff")
    if role == "resting_reduction" and handoff.working_reduction is not None:
        old_id = handoff.working_reduction.intent["newClientOrderId"]
        journal.cancel_limit(old_id, requested_at_ms=at_ms)
        handoff = finish_retained_demo_root(journal, copy(engine), client_id, at_ms=at_ms, staged_client_id=staged_id)
        if handoff.working_reduction is not None or set(handoff.orders) != {role}:
            raise UsdMObservationError("The undersized Leo reduction is not terminal")
    request = handoff.orders[role]
    expiry = at_ms + request["delay_ms"] + request["ttl_ms"] if record_runtime_expiry else None
    order = stage_demo_intent(journal, engine, request, handoff.position, filters, role=role,
                              decision_ms=at_ms, order_sequence=roles[role], namespace=namespace,
                              runtime_expiry_ms=expiry)
    return journal.submit_limit(order.intent["newClientOrderId"])
