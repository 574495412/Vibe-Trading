"""Opt-in bounded buy intents in the native cash-account execution lifecycle.

Only share deltas lost to cash fitting while known sale proceeds remain locked
can persist. No sale, new alpha, drift rebalance or simulated fill is introduced.
All admitted orders use native pricing, capacity, cash fit and commit methods.
"""

from dataclasses import replace
import math

import pandas as pd


class CashRebalanceRetryMixin:
    def __init__(self, config):
        super().__init__(config)
        value = config.get("cash_rebalance_retry_sessions", 0)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 20:
            raise ValueError("cash_rebalance_retry_sessions must be an integer in [0,20]")
        if value and (
            not (config.get("us_cash_account") or config.get("hk_cash_account"))
            or self.position_adjustment != "rebalance"
            or config.get("rebalance_mask") is None
            or config.get("interval", "1D") != "1D"
        ):
            raise ValueError("cash retry requires a daily cash rebalance account with an explicit execution mask")
        self.cash_rebalance_retry_sessions = value
        self._cash_retry_pending = {}
        self._cash_retry_journal = []
        self._cash_retry_sequence = 0
        self._cash_retry_can_enqueue = False

    def _cancel_cash_retry(self, symbol, timestamp, reason):
        intent = self._cash_retry_pending.pop(symbol)
        self._cash_retry_journal.append({"event": "cancel", "date": str(timestamp.date()),
            "id": intent["id"], "symbol": symbol, "remaining": intent["remaining"], "reason": reason})

    def prepare_target_rebalance_session(self, timestamp, data_map, codes, equity, *, scheduled, stopped, terminal):
        super().prepare_target_rebalance_session(timestamp, data_map, codes, equity,
            scheduled=scheduled, stopped=stopped, terminal=terminal)
        if not self.cash_rebalance_retry_sessions:
            return
        self._cash_retry_can_enqueue = scheduled and not stopped and not terminal
        if scheduled or stopped or terminal:
            reason = "terminal" if terminal else ("stopped" if stopped else "new_scheduled_target")
            for symbol in list(self._cash_retry_pending):
                self._cancel_cash_retry(symbol, timestamp, reason)
            return
        for symbol, intent in list(self._cash_retry_pending.items()):
            if self._bar_idx > intent["expires_bar"]:
                self._cancel_cash_retry(symbol, timestamp, "expired")
            elif any(e["symbol"] == symbol and e["kind"] != "dividend"
                     and intent["born_date"] < e["date"] <= str(timestamp.date()) for e in self._cash_events):
                # Never reuse a pre-action share quantity across a split,
                # delivery or unknown event. Fresh scheduled targets can later
                # plan on the new basis through the usual native guards.
                self._cancel_cash_retry(symbol, timestamp, "corporate_action")
        if self._cash_retry_pending:
            self._execute_cash_retry(timestamp, data_map, codes, equity)

    def after_rebalance_open_orders(self, wanted, filled, target_weights, timestamp):
        super().after_rebalance_open_orders(wanted, filled, target_weights, timestamp)
        if not self.cash_rebalance_retry_sessions or not self._cash_retry_can_enqueue:
            return
        sales = [r for r in self._cash_receivables if r["kind"] == "sale" and r["date"] is not None
                 and timestamp <= pd.Timestamp(r["date"]) and r["amount"] > 0]
        if not sales:
            return
        funded = {order.symbol: order.size for order in filled}
        budget = sum(max(0.0, w or 0.0) for w in target_weights.values())
        for order in wanted:
            remaining = order.size - funded.get(order.symbol, 0.0)
            if remaining <= 1e-8:
                continue
            if order.direction != 1 or order.leverage != 1:
                raise ValueError("cash retry supports unlevered long buys only")
            self._cash_retry_sequence += 1
            intent = {"id": self._cash_retry_sequence, "born_date": str(timestamp.date()), "born_bar": self._bar_idx,
                "expires_bar": self._bar_idx + self.cash_rebalance_retry_sessions, "remaining": remaining,
                "initial_unfilled": remaining, "target_weight": target_weights[order.symbol], "budget": budget}
            self._cash_retry_pending[order.symbol] = intent
            self._cash_retry_journal.append({"event": "enqueue", "date": str(timestamp.date()), "symbol": order.symbol,
                **intent, "locked_sale_proceeds": sum(r["amount"] for r in sales)})

    def _retry_order(self, order, size):
        self._active_symbol = order.symbol
        size = self.round_size(max(0.0, size), order.price)
        return replace(order, size=size, margin=self._calc_margin(order.symbol, size, order.price, 1),
                       commission=self.calc_commission(size, order.price, 1, True))

    def _execute_cash_retry(self, timestamp, data_map, codes, equity):
        from backtest.engines.base import _OpenOrder

        self._validate_rebalance_values(equity, positive=True)
        available = self.available_cash(timestamp)
        # Use the owning valuation hook, including evidenced suspensions,
        # rather than fabricating an executable quote for a held security.
        gross = max(0.0, equity - self.capital)
        budget = min(q["budget"] for q in self._cash_retry_pending.values())
        room = max(0.0, budget * equity - gross)
        wanted = []
        for symbol, intent in sorted(self._cash_retry_pending.items()):
            frame = data_map.get(symbol)
            if frame is None or timestamp not in frame.index:
                continue
            self._active_symbol = symbol
            bar = frame.loc[timestamp]
            if not self.can_execute(symbol, 1, bar):
                continue
            price = self.apply_slippage(self.execution_open(bar), 1)
            if not math.isfinite(price) or price <= 0:
                raise ValueError("invalid cash retry execution price")
            held = self.positions[symbol].size if symbol in self.positions else 0.0
            desired = max(0.0, intent["target_weight"] * equity / price - held)
            size = self.round_size(min(intent["remaining"], desired), price)
            if size > 0:
                wanted.append(_OpenOrder(symbol, 1, price, size, 1,
                    self._calc_margin(symbol, size, price, 1), self.calc_commission(size, price, 1, True)))
        total = sum(order.margin for order in wanted)
        if total > room + 1e-9:
            wanted = [self._retry_order(order, order.size * room / total) for order in wanted]
            wanted = [order for order in wanted if order.size > 0]
        _, admitted = self.constrain_rebalance_orders([], wanted, timestamp)
        funded = admitted if sum(order.cost for order in admitted) <= available + 1e-9 else (
            self._fit_rebalance_opens(admitted, [], timestamp) or [])
        if sum(order.cost for order in funded) > available + 1e-7:
            raise RuntimeError("cash retry overspent available cash")
        first_fill = len(self.fill_records)
        for order in funded:
            if order.symbol in self.positions:
                self._execute_position_increase(order, timestamp)
            else:
                self._execute_open_order(order, timestamp)
            self._cash_retry_pending[order.symbol]["remaining"] -= order.size
        self._cash_retry_journal.append({"event": "attempt", "date": str(timestamp.date()), "bar": self._bar_idx,
            "available_before": available, "open_equity_before": equity, "gross_before": gross,
            "pre_fee_budget": budget, "buy_notional_room": room, "first_fill_index": first_fill,
            "fill_count": len(self.fill_records) - first_fill,
            "intents": [{"symbol": s, **q} for s, q in sorted(self._cash_retry_pending.items())],
            "filled": [{"symbol": o.symbol, "quantity": o.size, "price": o.price, "fee": o.commission} for o in funded]})
        for symbol, intent in list(self._cash_retry_pending.items()):
            if intent["remaining"] <= 1e-8:
                self._cancel_cash_retry(symbol, timestamp, "completed")
