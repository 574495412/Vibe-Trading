"""GTC Leo grid candidate that advances depth only after a new order ID fills."""

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

import pandas as pd

TICK = "0.001"
LOT = "0.01"
GAP = "0.015"
LOT_SCALE = "1.4"
DEPTH = 13
GROSS = 8
FIVE_MINUTES_MS = 300_000
ROOT_PASSIVE_INTERVALS = 1
KEEP_UNCHANGED_PASSIVE_ROOT = False
DECEMBER_REPLAY_START_MS = 1796083200000
BASE_ROOT_DELAY_MS = 600
DECEMBER_ROOT_DELAY_MS = 600
ACTIVE_ROOT_TTL_MS = 500
REACTIVE_ROOT_END_MS = 1100
MISSING_QUOTE_END_MS = 3000
FIRST_ADD_DELAY_MS = 672
LATER_ADD_DELAY_MS = 159
PERSISTENT_TTL_MS = 2_592_000_000


def decimal(value):
    return Decimal(str(value))


def round_to(value, step):
    return (value / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step


def grid_layer(root_price, first_notional, level):
    price = round_to(root_price * (1 - Decimal(GAP) * level), Decimal(TICK))
    notional = first_notional * Decimal(LOT_SCALE) ** level
    return price, round_to(notional / price, Decimal(LOT))


def limit_order(quantity_key, quantity, price, ttl, delay=100):
    return {quantity_key: float(quantity), "limit_price": float(round_to(price, Decimal(TICK))),
            "delay_ms": delay, "ttl_ms": ttl}


def passive_root_ttl():
    if KEEP_UNCHANGED_PASSIVE_ROOT:
        return PERSISTENT_TTL_MS
    return FIVE_MINUTES_MS * ROOT_PASSIVE_INTERVALS


class SignalEngine:
    def __init__(self, *_args, **_kwargs):
        self.symbol = None
        self.root_quote = None
        self.root_limit = None
        self.root_price = None
        self.first_amount = None
        self.depth = 0
        self.last_buy_order = None
        self.ladder_weight = sum(Decimal(LOT_SCALE) ** level for level in range(DEPTH))
        self.arrival_ask = None
        self.reactive_root_delay = {}
        self.root_requote_delay = {}
        self.missing_quote_delay = {}
        self.missing_quote_armed = False
        self.root_fallback = None
        self.continuing_root = False
        self.hybrid_root_pending = False

    def root_size(self, size, price, state, minute):
        return size

    def generate(self, data_map):
        self.symbol, = data_map
        market = data_map[self.symbol]
        self.root_quote = market.get("root_bid_reference", market["root_quote_boundary"])
        self.arrival_ask = market.get("root_ask_at_arrival")
        self.reactive_root_delay = market.get("root_reactive_delay_ms", {})
        self.root_requote_delay = market.get("root_requote_delay_ms", {})
        self.missing_quote_delay = market.get("root_missing_quote_delay_ms", {})
        return {self.symbol: {"LONG": pd.Series(1.0, index=market.index),
                              "SHORT": pd.Series(0.0, index=market.index)}}

    def hedge_tape_decision_clocks(self, minute):
        clock = minute.value // 1_000_000
        if clock % FIVE_MINUTES_MS == 0:
            missing_quote = int(self.missing_quote_delay.get(minute, 0))
            if missing_quote:
                initial = clock + self.root_delay_ms(clock)
                expiry = clock + MISSING_QUOTE_END_MS
                if missing_quote == MISSING_QUOTE_END_MS:
                    return initial, expiry
                return initial, clock + missing_quote, expiry
            reactive = int(self.reactive_root_delay.get(minute, 0))
            if reactive:
                if reactive == REACTIVE_ROOT_END_MS:
                    return (clock + reactive,)
                return clock + reactive, clock + REACTIVE_ROOT_END_MS
            decision = clock + self.root_delay_ms(clock)
            requote = int(self.root_requote_delay.get(minute, 0))
            if requote:
                return decision, clock + requote, clock + REACTIVE_ROOT_END_MS
            if self.arrival_ask is not None:
                return decision, decision + ACTIVE_ROOT_TTL_MS
            return (decision,)
        return ()

    def root_delay_ms(self, clock):
        return DECEMBER_ROOT_DELAY_MS if clock >= DECEMBER_REPLAY_START_MS else BASE_ROOT_DELAY_MS

    def select_hedge_tape_clock_orders(self, _scores, state, timestamp):
        clock = timestamp.value // 1_000_000
        minute = timestamp.floor("min")
        offset = clock % FIVE_MINUTES_MS
        position = state["positions"].get(self.symbol, {}).get("LONG")
        active = state.get("pending_orders", {}).get(self.symbol, {}).get("LONG")
        missing_quote = int(self.missing_quote_delay.get(minute, 0))
        sunday_restriction = timestamp.weekday() == 6 and timestamp.hour >= 21
        if missing_quote:
            if offset == self.root_delay_ms(clock):
                self.missing_quote_armed = not position and not sunday_restriction
                if position and self.hybrid_root_pending and active is None:
                    return self.orders_for_position(position, start_next=True)
                return {}
            if not self.missing_quote_armed:
                return {}
        reactive = missing_quote or int(self.reactive_root_delay.get(minute, 0))
        if missing_quote:
            fallback = MISSING_QUOTE_END_MS
        elif reactive:
            fallback = REACTIVE_ROOT_END_MS
        else:
            fallback = self.root_delay_ms(clock) + ACTIVE_ROOT_TTL_MS
        if reactive != fallback and offset == fallback:
            if self.root_fallback is None:
                return {}
            size, price = self.root_fallback
            self.root_fallback = None
            self.continuing_root = self.depth == 1
            ttl = passive_root_ttl() - (fallback - self.root_delay_ms(clock))
            request = limit_order("target_quantity", size, price, ttl, delay=0)
            return {self.symbol: {"LONG": {"primary": request}}}
        requote = int(self.root_requote_delay.get(minute, 0))
        if requote and offset == requote:
            if (position or not active or active.get("execution") is not None
                    or decimal(active["limit_price"]) != self.root_limit):
                return {}
            size, price = decimal(active["target_quantity"]), self.root_limit
            self.root_fallback = size, price
            self.hybrid_root_pending = True
            request = limit_order("target_quantity", size, price, REACTIVE_ROOT_END_MS - requote, delay=0)
            request["execution"] = "aggressive"
            return {self.symbol: {"LONG": {"primary": request}}}
        if position:
            if self.hybrid_root_pending and active is None:
                # Advance a partially filled root when its final remainder expires.
                return self.orders_for_position(position, start_next=True)
            return {}
        if ROOT_PASSIVE_INTERVALS > 1 and active and not sunday_restriction:
            return {}
        quote = self.root_quote.get(minute)
        allowed = not sunday_restriction and quote is not None and quote > float(TICK)
        if allowed:
            price = decimal(quote) - Decimal(TICK)
            first_budget = decimal(state["equity"]) * GROSS / self.ladder_weight
            size = (first_budget / price).quantize(Decimal(LOT), rounding=ROUND_DOWN)
            size = self.root_size(size, price, state, minute)
            if (KEEP_UNCHANGED_PASSIVE_ROOT and active and active.get("execution") is None and size > 0
                    and decimal(active["target_quantity"]) == size
                    and decimal(active["limit_price"]) == round_to(price, Decimal(TICK))):
                return {}
        self.root_fallback = None
        self.continuing_root = False
        self.hybrid_root_pending = False
        if not allowed:
            return {self.symbol: {"LONG": {"primary": None}}}
        if size <= 0:
            return {self.symbol: {"LONG": {"primary": None}}} if KEEP_UNCHANGED_PASSIVE_ROOT else {}
        request = limit_order("target_quantity", size, price, passive_root_ttl(), delay=0)
        self.root_limit = decimal(request["limit_price"])
        self.first_amount = size * self.root_limit
        ask = self.arrival_ask.get(minute) if self.arrival_ask is not None else None
        if reactive:
            crossed = reactive < fallback
        else:
            crossed = ask is not None and 0 < ask <= request["limit_price"]
        if crossed:
            self.root_fallback = size, price
            self.hybrid_root_pending = True
            ttl = fallback - reactive if reactive else ACTIVE_ROOT_TTL_MS
            request.update(execution="aggressive", ttl_ms=ttl)
        return {self.symbol: {"LONG": {"primary": request}}}

    def select_hedge_tape_orders(self, _scores, state, _timestamp, fills):
        if not fills:
            return {}
        position = state["positions"].get(self.symbol, {}).get("LONG")
        if not position:
            self.root_limit = None
            self.root_price = None
            self.depth = 0
            self.last_buy_order = None
            self.root_fallback = None
            self.continuing_root = False
            self.hybrid_root_pending = False
            return {self.symbol: {"LONG": {"primary": None, "resting_reduction": None}}}
        if fills[-1]["action"] == "reduce":
            # The native book preserves the remainder of the same take profit.
            self.root_fallback = None
            self.continuing_root = False
            self.hybrid_root_pending = False
            return {}
        for fill in fills:
            if fill["action"] == "open":
                if self.root_limit is None:
                    raise ValueError("A new campaign requires an owned initial limit")
                # Price-improved execution changes cost, while the submitted limit anchors the grid.
                self.root_price = self.root_limit
            if fill["action"] in ("open", "increase") and fill["tape_order_id"] != self.last_buy_order:
                self.last_buy_order = fill["tape_order_id"]
                if self.continuing_root:
                    self.continuing_root = False
                else:
                    self.depth += 1
        if self.root_price is None:
            raise ValueError("Averaging requires an owned campaign root")
        return self.orders_for_position(position, fills[-1].get("tape_order_remaining_quantity", 0) <= 0)

    def orders_for_position(self, position, start_next):
        quantity = decimal(position["size"])
        scale = Decimal(LOT_SCALE)
        weight_fraction = (scale ** (self.depth - 1) - 1) / (scale ** (DEPTH - 1) - 1)
        target = Decimal(GAP) - Decimal("0.005") * weight_fraction
        take = decimal(position["entry_price"]) * (1 + target)
        changes = {"resting_reduction": limit_order("reduce_quantity", quantity, take, PERSISTENT_TTL_MS)}
        if start_next:
            self.root_fallback = None
            self.hybrid_root_pending = False
            self.continuing_root = False
            add = None
            if self.depth < DEPTH:
                price, extra = grid_layer(self.root_price, self.first_amount, self.depth)
                if extra > 0:
                    delay = FIRST_ADD_DELAY_MS if self.depth == 1 else LATER_ADD_DELAY_MS
                    add = limit_order("target_quantity", quantity + extra, price, PERSISTENT_TTL_MS, delay=delay)
            changes["primary"] = add
        return {self.symbol: {"LONG": changes}}
