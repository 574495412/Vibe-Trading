"""Drive the native Leo grid with causal HYPE quotes and its signed order journal."""

from argparse import ArgumentParser
import asyncio
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
import json
import logging
from pathlib import Path
from threading import Event, Thread
from time import monotonic_ns, time_ns
from traceback import walk_tb
from urllib.parse import urlencode

import pandas as pd
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from leo_binance_demo_grid import advance_retained_demo_root, stage_demo_intent
from leo_binance_order_preflight import NATIVE_SYMBOL, SYMBOL, leo_client_order_id
from leo_capture_live_book import URL
from leo_grid_budget import BudgetedLeoSignalEngine
from leo_grid_journal_resume import resume_verified_grid
from leo_partial_signal_engine import FIVE_MINUTES_MS, SignalEngine, TICK
from src.trading.connectors.binance import sdk
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_grid_journal import (
    LEO_ROOT_PREPARATION_MS,
    GridMarginAdmission,
    UsdMGridJournal,
)
from src.trading.connectors.binance.usdm_margin_reservations import (
    UsdMEntryBudgetExceeded,
    UsdMSharedMarginReservations,
    margin_account_scope,
    verified_available_usdt,
)
from src.trading.connectors.binance.usdm_order_recovery import nonnegative_decimal


LOG = logging.getLogger(__name__)
ACCOUNT_SOCKET_LOG = logging.getLogger(f"{__name__}.account_socket")
ACCOUNT_SOCKET_LOG.setLevel(logging.WARNING)
ZERO = Decimal(0)
QUOTE_FRESH_MS = 3_000
MINUTE_MS = 60_000
KLINE_URL = "wss://fstream.binance.com/market/ws/hypeusdt@kline_1m"
TRADE_URL = "wss://fstream.binance.com/public/ws/hypeusdt@trade"
ACCOUNT_ORDER_URL = "wss://fstream.binance.com/private/ws"
ACCOUNT_STREAM_RENEW_SECONDS = 30 * 60


def clock_ms():
    return time_ns() // 1_000_000


@dataclass(frozen=True)
class BookQuote:
    received_ms: int
    update_id: int
    bid: Decimal
    ask: Decimal
    transaction_ms: int | None = None
    event_ms: int | None = None

    @classmethod
    def parse(cls, payload, received_ms):
        if (payload.get("e"), payload.get("s")) != ("bookTicker", SYMBOL):
            raise ValueError("Expected an individual HYPEUSDT book ticker")
        bid, ask = (nonnegative_decimal(payload[key]) for key in ("b", "a"))
        if type(payload.get("u")) is not int or not ZERO < bid < ask:
            raise ValueError("Invalid HYPEUSDT top of book")
        transaction_ms, event_ms = payload.get("T"), payload.get("E")
        if (type(transaction_ms) is not int or type(event_ms) is not int or not 0 < transaction_ms <= event_ms
                or abs(received_ms - transaction_ms) > QUOTE_FRESH_MS):
            raise ValueError("HYPEUSDT book timestamp is stale or the host clock is out of sync")
        return cls(received_ms, payload["u"], bid, ask, transaction_ms, event_ms)

    def available_at(self, decision_ms):
        clocks = (self.received_ms, self.transaction_ms, self.event_ms)
        return all(0 <= decision_ms - clock <= QUOTE_FRESH_MS for clock in clocks if clock is not None)


@dataclass(frozen=True)
class PublicTrade:
    """One individual trade with its venue and local receipt clocks."""

    trade_id: int
    transaction_ms: int
    event_ms: int
    received_ms: int
    price: Decimal
    market_trade: bool
    buyer_maker: bool | None = None

    @classmethod
    def parse(cls, payload, received_ms):
        if (payload.get("e"), payload.get("s")) != ("trade", SYMBOL) or not isinstance(payload.get("X"), str):
            raise ValueError("Expected an individual HYPEUSDT trade with a trading classification")
        trade_id, transaction_ms, event_ms = (payload[key] for key in ("t", "T", "E"))
        price = nonnegative_decimal(payload["p"])
        if (any(type(value) is not int for value in (trade_id, transaction_ms, event_ms))
                or trade_id < 0 or not 0 < transaction_ms <= event_ms
                or abs(received_ms - event_ms) > QUOTE_FRESH_MS or price <= 0):
            raise ValueError("The HYPEUSDT individual trade has invalid clocks or price")
        maker = payload.get("m")
        if maker is not None and type(maker) is not bool:
            raise ValueError("The HYPEUSDT individual trade has an invalid maker side")
        return cls(trade_id, transaction_ms, event_ms, received_ms, price, payload["X"] == "MARKET", maker)


@dataclass(frozen=True)
class ClosedMinute:
    boundary_ms: int
    event_ms: int
    received_ms: int
    close: Decimal
    trade_boundary: tuple[PublicTrade, PublicTrade] | None = None
    closing_trade_id: int | None = None

    @classmethod
    def parse(cls, payload, received_ms):
        if (payload.get("e"), payload.get("s")) != ("kline", SYMBOL):
            raise ValueError("Expected a HYPEUSDT kline")
        bar = payload["k"]
        if bar.get("i") != "1m" or type(bar.get("x")) is not bool:
            raise ValueError("Expected an unambiguous HYPEUSDT one-minute kline state")
        if not bar["x"]:
            return None
        start_ms, end_ms, event_ms = bar["t"], bar["T"], payload["E"]
        if (any(type(value) is not int for value in (start_ms, end_ms, event_ms))
                or start_ms < 0 or start_ms % MINUTE_MS or end_ms != start_ms + MINUTE_MS - 1
                or event_ms <= end_ms or abs(received_ms - event_ms) > QUOTE_FRESH_MS):
            raise ValueError("The completed HYPEUSDT minute has invalid clocks")
        close = nonnegative_decimal(bar["c"])
        if close <= 0:
            raise ValueError("The completed HYPEUSDT minute has no positive close")
        last_trade = bar.get("L")
        if last_trade == -1 and bar.get("n") == 0:
            last_trade = None
        if last_trade is not None and (type(last_trade) is not int or last_trade < 0):
            raise ValueError("The completed HYPEUSDT minute has an invalid final trade ID")
        return cls(end_ms + 1, event_ms, received_ms, close, closing_trade_id=last_trade)

    def available_at(self, boundary_ms, decision_ms):
        return (self.boundary_ms == boundary_ms
                and boundary_ms <= max(self.event_ms, self.received_ms) <= decision_ms)

    @classmethod
    def from_boundary_trades(cls, previous, current):
        boundary = current.transaction_ms // MINUTE_MS * MINUTE_MS
        if (current.trade_id != previous.trade_id + 1
                or not boundary - MINUTE_MS <= previous.transaction_ms < boundary
                or previous.received_ms > current.received_ms
                or not (previous.market_trade and current.market_trade)):
            return None
        return cls(boundary, max(previous.event_ms, current.event_ms), current.received_ms,
                   previous.price, (previous, current), previous.trade_id)


class QuoteWindow:
    def __init__(self, on_trade=None):
        self.quotes = deque()
        self.minute = None
        self.trade_minute = None
        self.last_trade = None
        self.rejected_minute_boundary_ms = None
        self.on_trade = on_trade

    def add_minute(self, minute):
        if minute is None or minute.boundary_ms == self.rejected_minute_boundary_ms:
            return
        if self._conflicts(minute, self.trade_minute):
            return
        if self.minute is None or minute.boundary_ms > self.minute.boundary_ms:
            self.minute = minute
        else:
            self._conflicts(minute, self.minute)

    def reset_trade_continuity(self):
        self.last_trade = None

    def add_trade(self, trade):
        previous = self.last_trade
        if previous is not None and trade.trade_id <= previous.trade_id:
            return
        if previous is not None and (trade.transaction_ms < previous.transaction_ms
                                     or trade.received_ms < previous.received_ms):
            self.reset_trade_continuity()
            return
        self.last_trade = trade
        if self.on_trade is not None:
            self.on_trade(trade)
        if previous is None:
            return
        minute = ClosedMinute.from_boundary_trades(previous, trade)
        if minute is None or minute.boundary_ms == self.rejected_minute_boundary_ms:
            return
        if not self._conflicts(minute, self.minute):
            self.trade_minute = minute

    def _conflicts(self, minute, other):
        if other is None or minute.boundary_ms != other.boundary_ms:
            return False
        both_trade_ids = minute.closing_trade_id is not None and other.closing_trade_id is not None
        if minute.close == other.close and (not both_trade_ids or minute.closing_trade_id == other.closing_trade_id):
            return False
        self.rejected_minute_boundary_ms = minute.boundary_ms
        if self.minute is not None and self.minute.boundary_ms == minute.boundary_ms:
            self.minute = None
        if self.trade_minute is not None and self.trade_minute.boundary_ms == minute.boundary_ms:
            self.trade_minute = None
        LOG.warning("Conflicting final HYPEUSDT minute closes at %s", minute.boundary_ms)
        return True

    def closed_at(self, boundary_ms, decision_ms):
        if boundary_ms == self.rejected_minute_boundary_ms:
            return None
        return next((minute for minute in (self.minute, self.trade_minute)
                     if minute is not None and minute.available_at(boundary_ms, decision_ms)), None)

    def add(self, quote):
        if self.quotes and quote.update_id <= self.quotes[-1].update_id:
            return
        self.quotes.append(quote)
        cutoff = quote.received_ms - 2 * QUOTE_FRESH_MS
        while self.quotes[0].received_ms < cutoff:
            self.quotes.popleft()

    def at(self, decision_ms):
        return next((quote for quote in reversed(self.quotes)
                     if quote.available_at(decision_ms)), None)


def native_root(engine, boundary_ms, closed_minute, arrival_quote, equity):
    """Use the prior completed trade minute and the ask known at the native decision."""
    point = pd.Timestamp(boundary_ms, unit="ms", tz="UTC")
    delay = engine.root_delay_ms(boundary_ms)
    decision_ms = boundary_ms + delay
    if (closed_minute is None or not closed_minute.available_at(boundary_ms, decision_ms)
            or arrival_quote is None):
        return decision_ms, None
    if not arrival_quote.available_at(decision_ms):
        raise ValueError("The HYPEUSDT ask is outside the native decision window")
    frame = pd.DataFrame({"root_quote_boundary": [float(closed_minute.close)],
                          "root_ask_at_arrival": [float(arrival_quote.ask)]}, index=[point])
    scores = engine.generate({NATIVE_SYMBOL: frame})
    response = engine.select_hedge_tape_clock_orders(
        scores, {"positions": {}, "equity": equity}, pd.Timestamp(decision_ms, unit="ms", tz="UTC"),
    )
    request = response.get(NATIVE_SYMBOL, {}).get("LONG", {}).get("primary")
    if request:
        request["root_quote_receipt"] = {
            "source": "closed_trade_minute",
            "minute_boundary_ms": str(boundary_ms),
            "reference_close": str(closed_minute.close),
            "minute_event_ms": str(closed_minute.event_ms),
            "minute_received_ms": str(closed_minute.received_ms),
            "decision_ask": str(arrival_quote.ask),
            "ask_update_id": str(arrival_quote.update_id),
            "ask_received_ms": str(arrival_quote.received_ms),
        }
        if arrival_quote.transaction_ms is not None and arrival_quote.event_ms is not None:
            request["root_quote_receipt"].update(ask_transaction_ms=str(arrival_quote.transaction_ms),
                                                ask_event_ms=str(arrival_quote.event_ms))
        if closed_minute.trade_boundary is not None:
            previous, current = closed_minute.trade_boundary
            request["root_quote_receipt"].update(
                source="adjacent_public_trades", previous_trade_id=str(previous.trade_id),
                previous_trade_ms=str(previous.transaction_ms), previous_trade_received_ms=str(previous.received_ms),
                next_trade_id=str(current.trade_id), next_trade_ms=str(current.transaction_ms),
                next_trade_received_ms=str(current.received_ms),
            )
    return decision_ms, request


class LeoVenueRuntime:
    """Reconcile venue fills before applying one native order action."""

    def __init__(self, journal, filters, equity, *, clock=clock_ms, entries_paused=False,
                 new_signal_engine=SignalEngine, working_buy_margin=None, affordable_add_quantity=None):
        self.journal, self.filters, self.equity = journal, filters, equity
        self.clock = clock
        self.entries_paused = entries_paused
        self.new_signal_engine = new_signal_engine
        self.working_buy_margin = working_buy_margin
        self.affordable_add_quantity = affordable_add_quantity
        self.last_buy_margin_review = None
        self.fill_watch = ()
        self.submitting_fill_watch = None
        self.increases_after_ms = 0
        self.next_activation_ms = None
        self.next_order_check_ms = None

    def tick(self, now, quotes):
        self.next_order_check_ms = None
        journal = self.journal
        allow_increases = not self.entries_paused and now >= self.increases_after_ms
        for order in journal.recover_pending_orders():
            if order.status == "SUBMITTING":
                return "awaiting_owned_receipt"
            if order.status == "UNKNOWN" and order.broker_order_id is None:
                client = order.intent["newClientOrderId"]
                if self.entries_paused and order.intent["side"] == "BUY":
                    journal.abandon_unsent(client)
                    return "paused_unsent_buy"
                state = order.strategy_state or {}
                expiry = state.get("runtime_expiry_ms")
                observed = self.clock()
                if expiry is None or observed >= int(expiry):
                    self._expire_unsent(order, observed, recorded_expiry=expiry is not None)
                    return "expired_unsent"
                if state.get("retry_reduction_client_id"):
                    reduction = journal.order(state["retry_reduction_client_id"])
                    if reduction.reserved_reduction != Decimal(state["retry_position_quantity"]):
                        journal.abandon_unsent(client)
                        return "stale_passive_continuation"
                if state.get("passive_retry_root") and (
                    not allow_increases or not self._is_resting_buy(order, quotes.at(now), observed)
                ):
                    return "awaiting_passive_root_book"
                self._watch_root_deadline(order, observed)
                return self._dispatch(order, "submitted_staged")
        engine = self.new_signal_engine()
        boundary = now - now % FIVE_MINUTES_MS
        decision = boundary + engine.root_delay_ms(boundary)
        prepared = journal.prepared_flat_history(decision) if allow_increases and decision <= now < decision + QUOTE_FRESH_MS else None
        verified, history = prepared if prepared is not None else journal.startup_with_history()
        working = {order.intent["side"]: order for order in history if not order.released}
        buy, sell = working.get("BUY"), working.get("SELL")
        self.fill_watch = tuple(self._working_fill_watch(order) for order in working.values())
        self.submitting_fill_watch = None
        tail = max(((fill, order) for order in history for fill in order.fills), default=None,
                   key=lambda pair: (pair[0].timestamp_ms, pair[0].trade_id))
        stale_partial_buy = bool(buy and not verified.quantity and buy.executed)
        expired_buy = buy and not (self.entries_paused or stale_partial_buy) and self._should_cancel_buy(buy, now)
        if buy and (self.entries_paused or stale_partial_buy or expired_buy):
            canceled = journal.cancel_limit(buy.intent["newClientOrderId"], requested_at_ms=now)
            aggressive = (buy.strategy_state or {}).get("phase") == "aggressive_root"
            expired_flat_root = expired_buy and not verified.quantity and allow_increases
            if canceled.released and (aggressive or expired_flat_root):
                self.next_order_check_ms = now
            return "canceled_buy"
        if buy:
            self._watch_root_deadline(buy, now)
        if sell and not verified.quantity:
            journal.cancel_limit(sell.intent["newClientOrderId"], requested_at_ms=now)
            return "canceled_reduction"
        if tail and tail[1].intent["side"] == "SELL" and buy:
            if tail[0].timestamp_ms >= int((buy.strategy_state or {}).get("runtime_decision_ms", 0)):
                journal.cancel_limit(buy.intent["newClientOrderId"], requested_at_ms=now)
                return "canceled_entry_after_reduction"
        if buy and self.working_buy_margin is not None and self._nfi_reserve_needs_buy_margin(buy, now):
            journal.cancel_limit(buy.intent["newClientOrderId"], requested_at_ms=now)
            return "canceled_buy_for_nfi_reserve"

        engine.arrival_ask = pd.Series(dtype=float)
        if verified.quantity:
            phase = (buy.strategy_state or {}) if buy else {}
            if (allow_increases and phase.get("phase") == "aggressive_root" and buy.executed
                    and now >= int(phase["passive_expiry_ms"])):
                advance_retained_demo_root(journal, engine, buy.intent["newClientOrderId"], self.filters,
                                           at_ms=now, record_runtime_expiry=True)
                return "advanced_retained_root"
            resume_verified_grid(verified, history, engine, resume_at_ms=now, repair_working_orders=True)
            return self._manage_position(verified, history, engine, buy, sell, tail, now, allow_increases, quotes)
        if buy:
            return "holding_entry"
        if not allow_increases:
            return "holding_entry_guard"
        last_fill_ms = tail[0].timestamp_ms if tail else None
        return self._place_root(verified, history, engine, now, quotes, last_fill_ms)

    def _nfi_reserve_needs_buy_margin(self, buy, now):
        read_reserve, read_wallet = self.working_buy_margin
        try:
            reserve = read_reserve()
        except UsdMEntryBudgetExceeded:
            return True
        review = (buy.intent["newClientOrderId"], now // FIVE_MINUTES_MS, reserve)
        if review == self.last_buy_margin_review:
            return False
        # A signed available balance is already net of venue-held order margin.
        if read_wallet() < reserve:
            return True
        self.last_buy_margin_review = review
        return False

    def prepare_flat_entry(self, decision_ms):
        if self.entries_paused or self.clock() < self.increases_after_ms:
            return False
        return self.journal.prepare_flat_root(decision_ms)

    def _watch_root_deadline(self, order, now):
        if order.intent["side"] != "BUY":
            return
        state = order.strategy_state or {}
        if state.get("phase") == "aggressive_root":
            fallback = int(state["fallback_ms"])
            deadline = fallback if now < fallback else int(state.get("passive_expiry_ms", fallback))
        else:
            deadline = int(state.get("runtime_expiry_ms", now))
        if now < deadline:
            self.next_order_check_ms = deadline

    def _expire_unsent(self, order, observed, *, recorded_expiry):
        self.journal.abandon_unsent(order.intent["newClientOrderId"],
                                    expired_at_ms=observed if recorded_expiry else None)
        if recorded_expiry and (order.strategy_state or {}).get("phase") == "aggressive_root":
            self.next_order_check_ms = observed

    def _dispatch(self, order, success):
        self.submitting_fill_watch = self._working_fill_watch(order)
        submitted = self.journal.submit_limit(order.intent["newClientOrderId"])
        if submitted.executed > order.executed:
            # Submission already reconciled a signed fill. Recompute the grid without waiting for a poll.
            self.next_order_check_ms = self.clock()
        if submitted.status in {"NEW", "PARTIALLY_FILLED"} and submitted.broker_order_id is not None:
            watch = self._working_fill_watch(submitted)
            self.fill_watch = (*[item for item in self.fill_watch if item[1] != watch[1]], watch)
        self.submitting_fill_watch = None
        state = submitted.strategy_state or {}
        if submitted.status == "REJECTED":
            return "post_only_rejected" if state.get("binance_rejection_code") == "-5022" else "order_rejected"
        if submitted.status == "UNSENT_EXPIRED":
            if state.get("phase") == "aggressive_root" and state.get("runtime_expired_unsent") == "true":
                self.next_order_check_ms = self.clock()
            return "expired_unsent"
        return success

    @staticmethod
    def _working_fill_watch(order):
        return (order.intent["newClientOrderId"], order.intent["side"], Decimal(order.intent["price"]),
                order.executed, int((order.strategy_state or {}).get("runtime_decision_ms", 0)),
                order.broker_order_id)

    def _should_cancel_buy(self, buy, now):
        state = buy.strategy_state or {}
        if state.get("phase") != "aggressive_root":
            return now >= int(state.get("runtime_expiry_ms", now + 1))
        if now < int(state["fallback_ms"]):
            return False
        remainder = Decimal(buy.intent["quantity"]) - buy.executed
        return not (buy.executed and remainder * Decimal(buy.intent["price"]) < Decimal(state["replacement_minimum"]))

    def _place_root(self, position, history, engine, now, quotes, last_fill_ms):
        boundary = now - now % FIVE_MINUTES_MS
        decision = boundary + engine.root_delay_ms(boundary)
        if now < decision:
            return "awaiting_native_clock"
        # The native tape matches older orders at the decision millisecond before
        # checking whether the account is flat. A later close cannot reuse that gate.
        if last_fill_ms is not None and last_fill_ms > decision:
            return "awaiting_native_boundary"
        prefix = f"live:{boundary}:root"
        if any(int((order.strategy_state or {}).get("runtime_decision_ms", 0)) == decision for order in history):
            previous = next((order for order in reversed(history) if order.intent["side"] == "BUY"), None)
            retry = self._retry_rejected_root(previous, leo_client_order_id(prefix, 0), quotes.at(now))
            if retry is not None:
                return retry
            return self._continue_root(position, history, engine, now)
        if now >= decision + QUOTE_FRESH_MS:
            return "awaiting_native_boundary"
        minute, at = quotes.closed_at(boundary, decision), quotes.at(decision)
        if minute is None or at is None:
            return "awaiting_causal_quote"
        decision, request = native_root(engine, boundary, minute, at, self.equity())
        if not request:
            return "no_native_root"
        return self._submit(engine, position, request, "primary", decision, prefix)

    @staticmethod
    def _is_resting_buy(order, quote, now):
        return (quote is not None and quote.available_at(now)
                and Decimal(order.intent["price"]) < quote.ask)

    def _retry_rejected_root(self, previous, root_id, quote, *, reduction=None):
        if previous is None or previous.status != "REJECTED" or not previous.released or previous.broker_order_id is not None:
            return None
        intent = previous.intent
        state = previous.strategy_state or {}
        predecessor = intent["newClientOrderId"]
        if (state.get("binance_rejection_code") != "-5022" or not state.get("rejection_observed_ms")
                or state.get("phase") != "resting" or intent.get("timeInForce") != "GTX" or previous.executed
                or (state.get("continues_root") == "true") != (reduction is not None)
                or (predecessor not in {root_id, leo_client_order_id(root_id + ":fallback", 0)}
                    and state.get("passive_retry_root") != root_id)):
            return None
        expiry = int(state["runtime_expiry_ms"])
        observed = self.clock()
        if observed >= expiry:
            return "awaiting_native_boundary"
        if not self._is_resting_buy(previous, quote, observed) or quote.received_ms <= int(state["rejection_observed_ms"]):
            return "awaiting_passive_root_book"
        successor = {**intent, "newClientOrderId": leo_client_order_id(predecessor + ":passive-retry", 0)}
        retry_state = {
            "phase": "resting",
            "runtime_decision_ms": state["runtime_decision_ms"],
            "runtime_expiry_ms": state["runtime_expiry_ms"],
            "passive_retry_root": root_id,
        }
        if reduction is not None:
            retry_state.update(continues_root="true", retry_position_quantity=str(reduction.reserved_reduction),
                               retry_reduction_client_id=reduction.intent["newClientOrderId"])
        order = self.journal.record_intent(successor, strategy_state=retry_state)
        observed = self.clock()
        if observed >= expiry:
            self._expire_unsent(order, observed, recorded_expiry=True)
            return "expired_unsent"
        return self._dispatch(order, "resubmitted_passive_root")

    def _continue_root(self, position, history, engine, now):
        last = next((order for order in reversed(history) if order.intent["side"] == "BUY"), None)
        phase = (last.strategy_state or {}) if last else {}
        expired_locally = (last is not None and last.status == "UNSENT_EXPIRED"
                           and phase.get("runtime_expired_unsent") == "true")
        if (phase.get("phase") != "aggressive_root" or not (expired_locally or last.status in {"CANCELED", "EXPIRED"})
                or (last.executed and not position.quantity)
                or not int(phase["fallback_ms"]) <= now < int(phase["passive_expiry_ms"])):
            return "root_already_handled"
        deadline = int(phase["fallback_ms"])
        engine.symbol = NATIVE_SYMBOL
        engine.root_fallback = (Decimal(phase["target_size"]), Decimal(phase["fallback_price"]))
        engine.missing_quote_armed = phase["missing_quote_armed"] == "true"
        order = engine.select_hedge_tape_clock_orders({}, {"positions": {}}, pd.Timestamp(deadline, unit="ms", tz="UTC"))
        request = order.get(NATIVE_SYMBOL, {}).get("LONG", {}).get("primary")
        if not request:
            raise UsdMObservationError("The original native root fallback could not be recovered")
        return self._submit(engine, position, request, "primary", deadline,
                            last.intent["newClientOrderId"] + ":fallback", continues_root=bool(position.quantity))

    def _manage_position(self, position, history, engine, buy, sell, tail, now, allow_increases, quotes):
        journal = self.journal
        if tail[1].intent["side"] == "SELL" and sell and sell.reserved_reduction == position.quantity:
            return "holding_partial_reduction"
        desired = engine.orders_for_position({"size": position.quantity, "entry_price": position.entry_price},
                                             start_next=not (buy and buy.executed))[NATIVE_SYMBOL]["LONG"]
        take = desired["resting_reduction"]
        if sell and (sell.reserved_reduction != position.quantity or Decimal(sell.intent["price"]) != Decimal(str(take["limit_price"]))):
            if self._await_fill_activation(take, tail[0].timestamp_ms, self.clock()):
                return "awaiting_native_activation"
            canceled = journal.cancel_limit(sell.intent["newClientOrderId"], requested_at_ms=now)
            if canceled.released:
                # Reconcile again immediately so fills during cancellation determine the replacement.
                self.next_order_check_ms = now
            return "replacing_reduction"
        if sell is None:
            return self._submit(engine, position, take, "resting_reduction", now,
                                self._next_namespace(history, tail, "SELL"), fill_ms=tail[0].timestamp_ms)
        if allow_increases and buy is None:
            last_buy = next((order for order in reversed(history) if order.intent["side"] == "BUY"), None)
            phase = (last_buy.strategy_state or {}) if last_buy else {}
            root = tail[1]
            root_state = root.strategy_state or {}
            if (phase.get("continues_root") == "true" and root_state.get("phase") == "aggressive_root"
                    and root.executed == position.quantity
                    and root.executed + Decimal(last_buy.intent["quantity"]) == Decimal(root_state["target_size"])):
                retry = self._retry_rejected_root(last_buy, root.intent["newClientOrderId"], quotes.at(now), reduction=sell)
                if retry is not None and retry != "awaiting_native_boundary":
                    return retry
            if (phase.get("phase") == "aggressive_root" and last_buy.status == "CANCELED"
                    and Decimal(last_buy.intent["quantity"]) > last_buy.executed
                    and now < int(phase["passive_expiry_ms"])):
                return self._continue_root(position, history, engine, now)
            if desired.get("primary"):
                return self._submit(engine, position, desired["primary"], "primary", now,
                                    self._next_namespace(history, tail, "BUY"), fill_ms=tail[0].timestamp_ms)
        return "holding_grid"

    @staticmethod
    def _next_namespace(history, tail, side):
        previous = next((order.intent["newClientOrderId"] for order in reversed(history) if order.intent["side"] == side), "none")
        return f"live:{tail[0].trade_id}:{side}:{previous}"

    def _await_fill_activation(self, request, fill_ms, now):
        activation = fill_ms + request["delay_ms"]
        if now >= activation:
            return False
        self.next_activation_ms = activation
        return True

    def _submit(self, engine, position, request, role, decision, namespace, *, continues_root=False, fill_ms=None):
        now = self.clock()
        if fill_ms is not None and self._await_fill_activation(request, fill_ms, now):
            return "awaiting_native_activation"
        expiry = decision + request["delay_ms"] + request["ttl_ms"]
        if now >= expiry and request.get("execution") != "aggressive":
            return "expired_native_intent"
        if role == "primary":
            quantity = Decimal(str(request["target_quantity"])) - position.quantity
            price = Decimal(str(request["limit_price"]))
            minimum_notional = Decimal(self.filters["MIN_NOTIONAL"]["notional"])
            if quantity * price < minimum_notional:
                return "below_venue_minimum"
            if self.affordable_add_quantity is not None and position.quantity and not continues_root:
                affordable = self.affordable_add_quantity(price)
                step = Decimal(self.filters["LOT_SIZE"]["stepSize"])
                resized = min(quantity, affordable // step * step)
                if (resized < Decimal(self.filters["LOT_SIZE"]["minQty"])
                        or resized * price < minimum_notional):
                    # Leave the tier pending until wallet capacity changes.
                    self.increases_after_ms = self.clock() + 30_000
                    return "grid_add_below_funded_minimum"
                if resized < quantity:
                    LOG.info("Leo grid add reduced from %s to %s HYPE for available margin", quantity, resized)
                    request = {**request, "target_quantity": position.quantity + resized}
        order = stage_demo_intent(self.journal, engine, request, position, self.filters, role=role,
                                  decision_ms=decision, order_sequence=0, namespace=namespace,
                                  runtime_expiry_ms=expiry,
                                  continues_root=continues_root)
        now = self.clock()
        if now >= expiry:
            self._expire_unsent(order, now, recorded_expiry=True)
            return "expired_unsent"
        self._watch_root_deadline(order, now)
        return self._dispatch(order, f"submitted_{role}")


async def _read_market_stream(url, name, parse, apply, reset=None, *, skip_invalid_frame=False):
    while True:
        try:
            async with connect(url, open_timeout=6, close_timeout=2) as socket:
                while True:
                    raw = await asyncio.wait_for(socket.recv(), 8)
                    received = clock_ms()
                    try:
                        payload = json.loads(raw)
                        if not isinstance(payload, dict):
                            raise ValueError("Expected a Binance market event object")
                        frame = parse(payload, received)
                    except (ValueError, KeyError, UsdMObservationError):
                        if not skip_invalid_frame:
                            raise
                        # A rejected trade must not bridge a minute close. The
                        # next valid trade can resume on the existing socket.
                        if reset is not None:
                            reset()
                        continue
                    apply(frame)
        except (OSError, TimeoutError, WebSocketException, ValueError, KeyError, UsdMObservationError) as error:
            if reset is not None:
                reset()
            LOG.warning("HYPEUSDT %s disconnected (%s at %s)", name, type(error).__name__,
                        _error_location(error))
            await asyncio.sleep(1)


def _error_location(error):
    # Keep the failure site without logging a signed URL, an exchange payload, or locals.
    *_, (frame, line) = walk_tb(error.__traceback__)
    return f"{frame.f_code.co_name}:{line}"


async def stream_quotes(window):
    await asyncio.gather(
        _read_market_stream(URL, "book", BookQuote.parse, window.add, window.quotes.clear),
        _read_market_stream(KLINE_URL, "closed minute", ClosedMinute.parse, window.add_minute),
        _read_market_stream(TRADE_URL, "individual trades", PublicTrade.parse, window.add_trade,
                            window.reset_trade_continuity, skip_invalid_frame=True),
    )


async def stream_account_orders(config, observe, reconcile_on_connect):
    """Wake signed reconciliation through the USD-M private order stream."""
    if config.is_testnet:
        raise ValueError("Leo's private stream requires the verified mainnet account")
    loop = asyncio.get_running_loop()
    transient = sdk._require_ccxt().BaseError
    while True:
        try:
            exchange = sdk._usdm_order_exchange(config)
            result = await asyncio.to_thread(exchange.fapiprivate_post_listenkey)
            key = result.get("listenKey") if isinstance(result, dict) else None
            if not isinstance(key, str) or not key:
                raise ValueError("Binance did not return a user-data subscription key")
            query = urlencode({"listenKey": key, "events": "ORDER_TRADE_UPDATE"})
            async with connect(f"{ACCOUNT_ORDER_URL}?{query}", open_timeout=6, close_timeout=2,
                               logger=ACCOUNT_SOCKET_LOG) as socket:
                reconcile_on_connect()
                renewal = loop.time() + ACCOUNT_STREAM_RENEW_SECONDS
                while True:
                    try:
                        raw = await asyncio.wait_for(socket.recv(), max(0, renewal - loop.time()))
                    except TimeoutError:
                        await asyncio.to_thread(exchange.fapiprivate_put_listenkey)
                        renewal = loop.time() + ACCOUNT_STREAM_RENEW_SECONDS
                        continue
                    payload = json.loads(raw)
                    if not isinstance(payload, dict):
                        continue
                    payload = payload.get("data", payload)
                    if not isinstance(payload, dict):
                        continue
                    if payload.get("e") == "listenKeyExpired":
                        break
                    observe(payload)
        except (OSError, TimeoutError, WebSocketException, transient, ValueError) as error:
            # Exception messages can contain the subscription URL.
            LOG.warning("Leo account order stream disconnected (%s)", type(error).__name__)
        await asyncio.sleep(1)


def next_root_decision(now):
    boundary = now - now % FIVE_MINUTES_MS
    engine = SignalEngine()
    if boundary + engine.root_delay_ms(boundary) <= now:
        boundary += FIVE_MINUTES_MS
    return boundary + engine.root_delay_ms(boundary)


async def run(runtime, poll_seconds, stopped=None, *, prepare_mainnet_roots=False, account_stream=None):
    fill_hint = asyncio.Event()
    touched = set()
    crossed = set()
    account_noticed = {}

    def account_watches():
        working = getattr(runtime, "fill_watch", ())
        pending = getattr(runtime, "submitting_fill_watch", None)
        return {watch[0]: watch for watch in (*working, pending) if watch is not None}

    def observe_account_order(payload):
        order = payload.get("o")
        if payload.get("e") != "ORDER_TRADE_UPDATE" or not isinstance(order, dict):
            return
        if (order.get("s"), order.get("ps"), order.get("x")) != (SYMBOL, "BOTH", "TRADE"):
            return
        if order.get("X") not in ("PARTIALLY_FILLED", "FILLED") or not isinstance(order.get("c"), str):
            return
        working = account_watches()
        for client in account_noticed.keys() - working.keys():
            del account_noticed[client]
        watch = working.get(order["c"])
        if watch is None:
            return
        client, side, _, executed, decision_ms, known_id = watch
        venue_id, transaction_ms = order.get("i"), payload.get("T")
        if (order.get("S") != side or type(venue_id) is not int or venue_id <= 0
                or (known_id is not None and venue_id != known_id)
                or type(transaction_ms) is not int or transaction_ms < decision_ms):
            return
        try:
            filled = nonnegative_decimal(order.get("z"))
        except UsdMObservationError:
            return
        if filled > max(executed, account_noticed.get(client, ZERO)):
            account_noticed[client] = filled
            fill_hint.set()

    def reconcile_on_connect():
        if account_watches():
            fill_hint.set()

    def observe_trade(trade):
        if not trade.market_trade or trade.buyer_maker is None:
            return
        working = getattr(runtime, "fill_watch", ())
        touched.intersection_update(working)
        crossed.intersection_update(working)
        side = "BUY" if trade.buyer_maker else "SELL"
        for watch in working:
            _, order_side, limit, _, decision_ms, _ = watch
            if watch in crossed or side != order_side or trade.transaction_ms < decision_ms:
                continue
            through_limit = trade.price < limit if side == "BUY" else trade.price > limit
            if through_limit:
                # A same-price trade might only have consumed orders ahead of ours.
                crossed.add(watch)
                fill_hint.set()
            elif trade.price == limit and watch not in touched:
                touched.add(watch)
                fill_hint.set()

    window = QuoteWindow(on_trade=observe_trade if prepare_mainnet_roots else None)
    feeds = [asyncio.create_task(stream_quotes(window))]
    if account_stream is not None:
        feeds.append(asyncio.create_task(account_stream(observe_account_order, reconcile_on_connect)))

    async def pause(seconds, *, allow_fill_hint=False):
        if (allow_fill_hint and (prepare_mainnet_roots or account_stream is not None) and seconds > 0
                and (fill_hint.is_set() or account_watches())):
            if stopped is None:
                try:
                    await asyncio.wait_for(fill_hint.wait(), timeout=seconds)
                except TimeoutError:
                    pass
            else:
                ready = asyncio.create_task(fill_hint.wait())
                stopping = asyncio.create_task(asyncio.to_thread(stopped.wait, seconds))
                try:
                    await asyncio.wait((ready, stopping), return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in (ready, stopping):
                        task.cancel()
                    await asyncio.gather(ready, stopping, return_exceptions=True)
        elif stopped is None:
            await asyncio.sleep(seconds)
        else:
            await asyncio.to_thread(stopped.wait, seconds)

    try:
        transient = sdk._require_ccxt().BaseError
        last_prepared_gate = None
        while stopped is None or not stopped.is_set():
            wait_seconds = poll_seconds
            allow_fill_hint = True
            step = "tick"
            step_started = monotonic_ns()
            try:
                if prepare_mainnet_roots:
                    now = clock_ms()
                    decision = next_root_decision(now)
                    if decision != last_prepared_gate and decision - LEO_ROOT_PREPARATION_MS <= now:
                        step = "prepare_root"
                        if await asyncio.to_thread(runtime.prepare_flat_entry, decision):
                            last_prepared_gate = decision
                            await pause(max(0, (decision - clock_ms()) / 1000))
                            continue
                snapshot = QuoteWindow()
                snapshot.quotes.extend(window.quotes)
                snapshot.minute = window.minute
                snapshot.trade_minute = window.trade_minute
                snapshot.rejected_minute_boundary_ms = window.rejected_minute_boundary_ms
                tick_ms = clock_ms()
                fill_hint.clear()
                step = "tick"
                step_started = monotonic_ns()
                result = await asyncio.to_thread(runtime.tick, tick_ms, snapshot)
                if not result.startswith(("awaiting_", "holding_")):
                    LOG.info("Leo %s", result)
                if result == "awaiting_native_activation":
                    wait_seconds = max(0, (runtime.next_activation_ms - clock_ms()) / 1000)
                    allow_fill_hint = account_stream is not None
                if result == "awaiting_native_boundary":
                    next_boundary = (tick_ms // FIVE_MINUTES_MS + 1) * FIVE_MINUTES_MS
                    now = clock_ms()
                    if prepare_mainnet_roots:
                        decision = next_boundary + SignalEngine().root_delay_ms(next_boundary)
                        preparation_at = decision - LEO_ROOT_PREPARATION_MS
                        next_boundary = preparation_at if now < preparation_at else decision
                    await pause(max(0, (next_boundary - now) / 1000))
                    continue
                if result == "awaiting_native_clock":
                    now = clock_ms()
                    boundary = now - now % FIVE_MINUTES_MS
                    decision = boundary + SignalEngine().root_delay_ms(boundary)
                    await pause(max(0, (decision - now) / 1000))
                    continue
            except UsdMEntryBudgetExceeded as error:
                runtime.increases_after_ms = clock_ms() + 30_000
                LOG.warning("Leo increases deferred (%s)", error)
            except (UsdMObservationError, transient, ValueError) as error:
                LOG.warning("Leo step deferred (%s at %s) step=%s elapsed_ms=%d", type(error).__name__,
                            _error_location(error), step, (monotonic_ns() - step_started) // 1_000_000)
            if runtime.next_order_check_ms is not None:
                wait_seconds = min(wait_seconds, max(0, (runtime.next_order_check_ms - clock_ms()) / 1000))
            await pause(wait_seconds, allow_fill_hint=allow_fill_hint)
    finally:
        for feed in feeds:
            feed.cancel()
        await asyncio.gather(*feeds, return_exceptions=True)


def read_venue(credential_path):
    if credential_path.is_symlink() or credential_path.stat().st_mode & 0o077:
        raise ValueError("The production credentials overlay must be a private file")
    credentials = json.loads(credential_path.read_text())["exchange"]
    config = sdk.BinanceConfig.from_mapping({"profile": "live-readonly", "market_type": "usdm",
                                             "api_key": credentials["key"], "api_secret": credentials["secret"]})
    exchange = sdk._usdm_order_exchange(config)
    exchange.load_time_difference()
    balance = exchange.fapiprivatev3_get_balance()
    usdt, = (row for row in balance if row["asset"] == "USDT")
    scope = margin_account_scope("mainnet", usdt["accountAlias"])
    verified_available_usdt(exchange.fapiprivate_get_accountconfig(), balance, scope, "mainnet")
    market, = (row for row in exchange.fapipublic_get_exchangeinfo()["symbols"] if row["symbol"] == SYMBOL)
    if (market.get("status"), market.get("contractType")) != ("TRADING", "PERPETUAL"):
        raise UsdMObservationError("HYPEUSDT perpetual is not enabled at the venue")
    filters = {row["filterType"]: row for row in market["filters"]}
    if Decimal(filters["PRICE_FILTER"]["tickSize"]) != Decimal(TICK):
        raise UsdMObservationError("Native Leo tick differs from the HYPEUSDT filter")
    return config, exchange, scope, filters


def run_trading(credential_path, journal_path, ledger, poll_seconds, stopped=None, *,
                reserve_for_incumbent_usdt=ZERO, max_position_notional_usdt=None,
                margin_type="CROSSED", entries_paused=False, full_grid_budget=False, orderwise_budget=False,
                read_nfi_reserve=None):
    if full_grid_budget and orderwise_budget:
        raise ValueError("Choose one Leo margin policy")
    if (full_grid_budget or orderwise_budget) and (not callable(read_nfi_reserve) or margin_type != "CROSSED"):
        raise ValueError("Budgeted Leo requires the live NFI reserve reader and cross margin")
    config, exchange, scope, filters = read_venue(credential_path)
    if scope != ledger.account_scope:
        raise UsdMObservationError("Leo credentials do not belong to the incumbent's wallet")
    commission = exchange.fapiprivate_get_commissionrate({"symbol": SYMBOL})
    fee = nonnegative_decimal(commission["takerCommissionRate"])

    def reserved_margin(fields):
        price, qty = Decimal(fields["price"]), Decimal(fields["quantity"])
        mark = nonnegative_decimal(exchange.fapipublic_get_premiumindex({"symbol": SYMBOL})["markPrice"])
        return qty * (price / 16 + max(ZERO, price - mark) + max(price, mark) * fee)

    def equity():
        account = exchange.fapiprivatev3_get_account()
        row, = (asset for asset in account["assets"] if asset["asset"] == "USDT")
        return nonnegative_decimal(row["marginBalance"])

    with ledger.hold_leo_worker():
        admission = GridMarginAdmission(ledger, reserved_margin, reserve_for_incumbent_usdt=reserve_for_incumbent_usdt,
                                        max_position_notional_usdt=max_position_notional_usdt, margin_type=margin_type,
                                        read_incumbent_reserve=read_nfi_reserve, taker_fee_rate=fee)
        journal = UsdMGridJournal(journal_path, config, SYMBOL,
                                  margin_admission=admission, enable_leo_mainnet=True)

        def grid_cash_budget():
            # The exchange has already debited filled and working NFI margin.
            # The reader supplies extra USDT reserved for future entries and rebuys.
            balance = sdk.read_usdm_shared_margin_balance(config, scope)
            return balance - admission.incumbent_reserve()

        def new_budgeted_engine():
            return BudgetedLeoSignalEngine(grid_cash_budget, fee, Decimal(filters["MIN_NOTIONAL"]["notional"]))

        def read_signed_available():
            return sdk.read_usdm_shared_margin_balance(config, scope, allow_negative=True)

        def affordable_add_quantity(price):
            available = read_signed_available() - ledger.pending_margin() - admission.incumbent_reserve()
            margin_per_unit = reserved_margin({"quantity": "1", "price": str(price)})
            return max(ZERO, available) / margin_per_unit

        runtime = LeoVenueRuntime(
            journal, filters, equity, entries_paused=entries_paused,
            new_signal_engine=new_budgeted_engine if full_grid_budget else SignalEngine,
            working_buy_margin=(admission.incumbent_reserve, read_signed_available) if orderwise_budget else None,
            affordable_add_quantity=affordable_add_quantity if orderwise_budget else None,
        )
        async def account_orders(observe, reconcile_on_connect):
            await stream_account_orders(config, observe, reconcile_on_connect)

        LOG.info("Leo HYPEUSDT execution started")
        asyncio.run(run(runtime, poll_seconds, stopped, prepare_mainnet_roots=True, account_stream=account_orders))


class EmbeddedLeo:
    """Reuse the running Freqtrade Python process without sharing its mutable exchange client."""

    def __init__(self, settings, ledger, *, read_nfi_reserve=None):
        self.credential_path = Path(settings["credentials"])
        self.journal_path = Path(settings["journal"])
        self.poll_seconds = float(settings.get("poll_seconds", 1))
        if (not self.credential_path.is_absolute() or not self.journal_path.is_absolute()
                or self.poll_seconds <= 0 or self.journal_path.resolve() == ledger.path.resolve()):
            raise ValueError("Leo needs private local paths and a positive poll interval")
        self.ledger = ledger
        self.risk_limits = {name: nonnegative_decimal(str(settings[name])) for name in (
            "reserve_for_incumbent_usdt", "max_position_notional_usdt",
        ) if name in settings}
        if "margin_type" in settings:
            self.risk_limits["margin_type"] = settings["margin_type"]
        for name in ("entries_paused", "full_grid_budget", "orderwise_budget"):
            if name in settings:
                if type(settings[name]) is not bool:
                    raise ValueError(f"Leo {name} must be an explicit boolean")
                self.risk_limits[name] = settings[name]
        full_grid = self.risk_limits.get("full_grid_budget")
        orderwise = self.risk_limits.get("orderwise_budget")
        if full_grid and orderwise:
            raise ValueError("Choose one Leo margin policy")
        if full_grid or orderwise:
            if not callable(read_nfi_reserve):
                raise ValueError("Budgeted Leo requires a live NFI reserve reader")
            if self.risk_limits.get("margin_type", "CROSSED") != "CROSSED":
                raise ValueError("Budgeted Leo requires cross margin")
            self.risk_limits["read_nfi_reserve"] = read_nfi_reserve
        self._stopped = Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stopped.clear()
        self._thread = Thread(target=self._serve, name="leo-hype-usdm", daemon=True)
        self._thread.start()

    def _serve(self):
        try:
            run_trading(self.credential_path, self.journal_path, self.ledger, self.poll_seconds, self._stopped,
                        **self.risk_limits)
        except Exception as error:
            LOG.error("Embedded Leo stopped (%s)", type(error).__name__)

    def stop(self):
        self._stopped.set()
        if self._thread is not None:
            self._thread.join(timeout=1)


def cli():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--trade", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if args.trade and (not args.ledger or not args.journal or args.poll_seconds <= 0):
        parser.error("--trade requires --ledger, --journal and a positive poll interval")
    _, exchange, scope, _ = read_venue(args.credentials)
    if not args.trade:
        HYPE, = exchange.fapiprivate_get_symbolconfig({"symbol": SYMBOL})
        print(json.dumps({"market": SYMBOL, "margin_type": HYPE["marginType"], "leverage": HYPE["leverage"],
                          "authenticated": True, "orders_submitted": 0}))
        return
    ledger = UsdMSharedMarginReservations(args.ledger, scope, "mainnet")
    run_trading(args.credentials, args.journal, ledger, args.poll_seconds)


if __name__ == "__main__":
    try:
        cli()
    except Exception as error:
        raise SystemExit(f"Leo runtime stopped ({type(error).__name__})") from None
