"""Opt-in native US cash day orders planned after completed daily bars.

Supported SignalEngine interface: plan_cash_day_orders(bars, state, timestamp).
Every request expires on the next master session. Native commits retain cash,
whole shares, settlement, actions, capacity, fills and terminal accounting.
Daily touch matching is a research assumption, not an order-book certificate.
"""
from copy import deepcopy
import json
import math
from pathlib import Path

import pandas as pd

from backtest.engines.base import _OpenOrder


class CashDayOrdersMixin:
    def __init__(self, config):
        super().__init__(config)
        enabled = config.get("us_cash_day_orders", False)
        if not isinstance(enabled, bool):
            raise ValueError("us_cash_day_orders must be boolean")
        if enabled and (not config.get("us_cash_account") or not config.get("us_whole_shares")
                        or config.get("leverage", 1) != 1 or config.get("interval", "1D") != "1D"
                        or config.get("cash_rebalance_retry_sessions", 0) or config.get("equity_profit_guard")
                        or config.get("entry_feasibility") or config.get("position_adjustment", "hold") != "hold"):
            raise ValueError("day orders require daily unlevered US whole-share cash hold mode without other execution policies")
        self.us_cash_day_orders = enabled
        self._day_pending = []
        self._day_seen_ids = set()
        self._day_campaigns = {}
        self._day_journal = []
        self._day_fee_context = None
        self._day_active_order = None

    def configure_cash_day_orders(self, planner, dates, data_map, codes):
        if not self.us_cash_day_orders:
            if planner is not None:
                raise ValueError("plan_cash_day_orders requires explicit us_cash_day_orders")
            return
        if not callable(planner):
            raise ValueError("us_cash_day_orders requires a callable planner")
        self._day_planner = planner
        self._day_frames = data_map
        self._day_codes = codes
        self._day_dates = dates
        if len(dates):
            prefix = sorted(set().union(*(set(f.index[f.index < dates[0]]) for f in data_map.values())))
            if prefix:
                self._bar_idx = -1
                self._bar_ts = prefix[-1]
                self._observe_day_close(prefix[-1], bootstrap=True)

    def _record_fill(self, **kwargs):
        if self._day_active_order is not None:
            kwargs["reason"] = "cash_day_" + self._day_active_order["kind"]
        return super()._record_fill(**kwargs)

    def _day_bar(self, symbol, timestamp, *, required):
        frame = self._day_frames.get(symbol)
        if frame is None or timestamp not in frame.index:
            if required:
                raise ValueError(f"UNKNOWN_DAY_ORDER_QUOTE:{symbol}:{timestamp}")
            return None
        row = frame.loc[timestamp]
        values = [float(row[k]) for k in ("open", "high", "low", "close")]
        o, h, l, c = values
        tolerance = h * 1e-10
        if not all(math.isfinite(v) and v > 0 for v in values) or l > min(o, c) + tolerance or h + tolerance < max(o, c) or h < l:
            raise ValueError(f"INVALID_DAY_ORDER_OHLC:{symbol}:{timestamp}")
        return row

    def _day_event(self, symbol, timestamp):
        return any(e["symbol"] == symbol and e["kind"] not in {"dividend", "cash_dividend"}
                   and e["date"] == str(timestamp.date()) for e in self._cash_events)

    def before_rebalance_bar(self, timestamp, data_map, codes):
        stopped = super().before_rebalance_bar(timestamp, data_map, codes)
        if not self.us_cash_day_orders or stopped:
            return stopped
        remaining = []
        # Market opens precede intraday touches. Sale proceeds remain locked by
        # the native cash account regardless of how same-day touches are sorted.
        pending = sorted(enumerate(self._day_pending), key=lambda p: (p[1]["kind"] != "sell_open", p[0]))
        for _, order in pending:
            if not pd.Timestamp(order["observed_at"]) < timestamp:
                raise ValueError("Day orders cannot execute on their observation bar")
            symbol = order["symbol"]
            if self._day_event(symbol, timestamp):
                if symbol in self.positions:
                    raise ValueError(f"UNKNOWN_DAY_ORDER_ACTION_UNITS:{symbol}:{timestamp}")
                self._day_journal.append(dict(event="cancel", date=str(timestamp.date()), order=order, reason="corporate_action"))
                continue
            if order["kind"] == "sell_close":
                remaining.append(order)
                continue
            self._match_day_order(order, timestamp)
        self._day_pending = remaining
        return stopped

    def _match_day_order(self, order, timestamp):
        symbol, kind = order["symbol"], order["kind"]
        pos = self.positions.get(symbol)
        record = dict(event="resolve", date=str(timestamp.date()), order=order, fill_count=0)
        self._day_journal.append(record)
        if kind != "buy_limit":
            campaign = self._day_campaigns.get(symbol)
            if pos is None or campaign is None or campaign["id"] != order["campaign_id"] or campaign["entry_time"] != pos.entry_time.isoformat():
                record["status"] = "cancel_campaign_changed"
                return
            if pos.size != order["quantity"]:
                raise ValueError("Day exit quantity changed without a compatible unit contract")
        elif pos is not None:
            record["status"] = "cancel_already_held"
            return
        bar = self._day_bar(symbol, timestamp, required=kind != "buy_limit")
        if bar is None:
            record["status"] = "expire_unknown_unheld_quote"
            return
        self._active_symbol = symbol
        if not self.can_execute(symbol, 1 if kind == "buy_limit" else 0, bar):
            if kind != "buy_limit":
                raise ValueError(f"UNKNOWN_DAY_ORDER_EXIT_BLOCKED:{symbol}:{timestamp}")
            record["status"] = "expire_market_rule"
            return
        o, low = float(bar["open"]), float(bar["low"])
        if kind in {"buy_limit", "sell_stop"} and low > order["price"]:
            record["status"] = "expire_untouched"
            return
        raw = min(o, order["price"]) if kind in {"buy_limit", "sell_stop"} else float(bar["close"] if kind == "sell_close" else o)
        self._day_active_order = order
        first = len(self.fill_records)
        try:
            if kind == "buy_limit":
                reference = self.apply_slippage(raw, 1)
                price = min(reference, order["price"])
                self._day_fee_context = dict(cost_reference_price=reference)
                size = float(order["quantity"])
                planned = _OpenOrder(symbol=symbol, direction=1, price=price, size=size, leverage=1.,
                    margin=self._calc_margin(symbol, size, price, 1.), commission=self.calc_commission(size, price, 1, True))
                fitted = [planned] if planned.cost <= self.available_cash(timestamp) + 1e-9 else self._fit_rebalance_opens([planned], [], timestamp)
                for candidate in fitted or []:
                    self._execute_open_order(candidate, timestamp)
                    self._day_campaigns[symbol] = dict(id=order["id"], entry_time=timestamp.isoformat(), metadata=deepcopy(order["metadata"]))
                record.update(raw_fill_price=raw, execution_price=price, cost_reference_price=reference,
                              slippage_cost_in_fee_per_share=reference-price)
            else:
                price = self.apply_slippage(raw, -1)
                self._close_position(symbol, price, timestamp, "cash_day_" + kind)
                self._day_campaigns.pop(symbol, None)
                record.update(raw_fill_price=raw, execution_price=price)
        finally:
            self._day_fee_context = None
            self._day_active_order = None
        record.update(first_fill_index=first, fill_count=len(self.fill_records)-first,
                      status="filled" if len(self.fill_records) > first else "expire_insufficient_settled_cash")

    def _observe_day_close(self, timestamp, *, bootstrap=False):
        bars = {symbol: frame.loc[timestamp].to_dict() for symbol, frame in self._day_frames.items() if timestamp in frame.index}
        positions = {}
        equity = float(self.capital)
        for symbol, pos in self.positions.items():
            bar = self._day_bar(symbol, timestamp, required=True)
            campaign = self._day_campaigns.get(symbol)
            if campaign is None or campaign["entry_time"] != pos.entry_time.isoformat():
                raise ValueError(f"UNKNOWN_DAY_ORDER_CAMPAIGN:{symbol}:{timestamp}")
            equity += pos.size * float(bar["close"])
            positions[symbol] = dict(size=pos.size, entry_time=pos.entry_time.isoformat(), entry_price=pos.entry_price,
                held_bars=self._bar_idx-pos.entry_bar_idx+1, campaign=deepcopy(campaign))
        state = dict(equity=equity, available_cash=float(self.available_cash(timestamp)), positions=positions,
                     bootstrap=bootstrap)
        requests = self._day_planner(deepcopy(bars), deepcopy(state), timestamp)
        if not isinstance(requests, list) or len(requests) > 2048:
            raise ValueError("Day order planner must return a bounded list")
        accepted = []
        for request in requests:
            if not isinstance(request, dict):
                raise ValueError("Day order must be a dictionary")
            order = deepcopy(request)
            kind, symbol, identifier, qty = [order.get(k) for k in ("kind", "symbol", "id", "quantity")]
            if kind not in {"buy_limit", "sell_stop", "sell_open", "sell_close"} or symbol not in self._day_codes:
                raise ValueError("Unsupported day order kind or symbol")
            if not isinstance(identifier, str) or not 1 <= len(identifier) <= 160 or identifier in self._day_seen_ids:
                raise ValueError("Unique nonempty day order ID required")
            if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
                raise ValueError("Positive integer day order quantity required")
            if kind in {"buy_limit", "sell_stop"}:
                value = order.get("price")
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
                    raise ValueError("Finite positive day trigger price required")
            if kind == "buy_limit":
                if symbol in positions:
                    raise ValueError("Day buy cannot increase a held campaign")
                metadata = order.setdefault("metadata", {})
                if not isinstance(metadata, dict) or len(json.dumps(metadata, allow_nan=False)) > 4096:
                    raise ValueError("Bounded finite JSON entry metadata required")
            elif symbol not in positions or order.get("campaign_id") != positions[symbol]["campaign"]["id"] or qty != positions[symbol]["size"]:
                raise ValueError("Day exit must reference the full actual funded campaign")
            key = (symbol, kind)
            if any((v["symbol"], v["kind"]) == key for v in accepted):
                raise ValueError("Duplicate same-kind day request for symbol")
            order["observed_at"] = timestamp.isoformat()
            self._day_seen_ids.add(identifier)
            accepted.append(order)
        self._day_pending = accepted
        self._day_journal.append(dict(event="plan", date=str(timestamp.date()), bootstrap=bootstrap,
                                      equity=equity, available_cash=state["available_cash"], orders=accepted))

    def after_rebalance_bar(self, timestamp, data_map, codes):
        if self.us_cash_day_orders:
            for order in self._day_pending:
                if order["kind"] != "sell_close":
                    raise ValueError("Unexpected unresolved intraday day order")
                self._match_day_order(order, timestamp)
            self._day_pending = []
            if timestamp != self._day_dates[-1]:
                self._observe_day_close(timestamp)
        return super().after_rebalance_bar(timestamp, data_map, codes)

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.us_cash_day_orders:
            (Path(run_dir) / "artifacts/cash_day_orders.json").write_text(json.dumps(self._day_journal, indent=2, allow_nan=False))
