"""Opt-in daily US/HK cash accounting through native BaseEngine hooks.

This is a local research extension, not upstream-certified brokerage behavior.
Settlement uses a supplied, frozen business-day calendar; settlement and
payment dates release buying power only on the following session (close-time
availability assumption). Unknown cash claims are never spendable. Securities
with unmodeled material events fail the run while held, rather than silently
forward-filling an obsolete security. All fills/NAV remain owned by BaseEngine.
"""
from __future__ import annotations

from dataclasses import replace
import json
import math
from pathlib import Path

import pandas as pd


class USCashAccountMixin:
    def __init__(self, config):
        super().__init__(config)
        self.us_cash_account = config.get("us_cash_account", False)
        if not isinstance(self.us_cash_account, bool):
            raise ValueError("us_cash_account must be boolean")
        self.hk_cash_account = config.get("hk_cash_account", False)
        if not isinstance(self.hk_cash_account, bool):
            raise ValueError("hk_cash_account must be boolean")
        if self.us_cash_account and self.hk_cash_account:
            raise ValueError("choose exactly one market cash contract")
        self.cash_account_enabled = self.us_cash_account or self.hk_cash_account
        prefix = "hk" if self.hk_cash_account else "us"
        self._cash_receivables = []
        self._cash_journal = []
        self._action_journal = []
        self._event_cursor = 0
        self._pending_child_sales = {}
        self._terminated = set()
        self._settlement_days = pd.DatetimeIndex(config.get(f"{prefix}_settlement_dates", []))
        self._cash_events = sorted(config.get(f"{prefix}_corporate_actions", []), key=lambda e: (e["date"], e.get("priority", 1), e["symbol"]))
        self._claim_value = config.get(f"{prefix}_unknown_cash_claim_value", "gross")
        if self.cash_account_enabled:
            if self.default_leverage != 1 or (self.us_cash_account and not config.get("us_whole_shares", False)):
                raise ValueError("cash accounting requires unlevered whole-share orders")
            if self.hk_cash_account and not config.get("hk_require_explicit_lots", False):
                raise ValueError("HK cash accounting requires explicit board lots")
            if not self._settlement_days.is_unique or not self._settlement_days.is_monotonic_increasing or len(self._settlement_days) < 3:
                raise ValueError("US cash accounting requires sorted unique settlement dates")
            if self._claim_value not in {"gross", "zero"}:
                raise ValueError("unknown cash claim value must be gross or zero")
            for event in self._cash_events:
                if event["kind"] not in {"dividend", "split", "distribution", "merger", "unsupported"}:
                    raise ValueError("unsupported corporate-action schema")
                pd.Timestamp(event["date"])
                if not event.get("source"):
                    raise ValueError("corporate actions require source evidence")
                for name in ("amount", "ratio"):
                    if name in event and (not math.isfinite(float(event[name])) or float(event[name]) < 0):
                        raise ValueError(f"invalid corporate-action {name}")
                if event["kind"] == "split" and float(event.get("ratio", 0)) <= 0:
                    raise ValueError("split ratio must be positive")
                if event.get("pay_date") and event["pay_date"] < event["date"]:
                    raise ValueError("payment before entitlement date")

    def available_cash(self, timestamp):
        if not self.cash_account_enabled:
            return super().available_cash(timestamp)
        return self.capital - sum(r["amount"] for r in self._cash_receivables
                                  if r["date"] is None or timestamp <= pd.Timestamp(r["date"]))

    def projected_reduction_buying_power(self, reductions, timestamp):
        if self.cash_account_enabled:
            return 0.0
        return super().projected_reduction_buying_power(reductions, timestamp)

    def _settlement_date(self, timestamp):
        future = self._settlement_days[self._settlement_days > timestamp]
        if self.hk_cash_account:
            lag = 2
        elif timestamp < pd.Timestamp("2017-09-05"):
            lag = 3
        else:
            lag = 2 if timestamp < pd.Timestamp("2024-05-28") else 1
        if len(future) < lag:
            raise ValueError("settlement calendar does not cover trade")
        return str(future[lag - 1].date())

    def _defer_sale(self, timestamp, amount, symbol):
        if amount < -1e-8:
            raise ValueError("sale fees exceed cash proceeds")
        self._cash_receivables.append({"date": self._settlement_date(timestamp), "amount": amount, "symbol": symbol, "kind": "sale"})

    def _close_position(self, symbol, exit_price, exit_time, reason):
        before = self.capital
        held = symbol in self.positions
        super()._close_position(symbol, exit_price, exit_time, reason)
        if self.cash_account_enabled and held:
            self._defer_sale(exit_time, self.capital - before, symbol)

    def after_position_adjustment(self, **kwargs):
        super().after_position_adjustment(**kwargs)
        if self.cash_account_enabled and kwargs["action"] == "partial_reduction":
            credit = kwargs["released_margin"] + kwargs["realized_pnl"] - kwargs["trading_fee"]
            self._defer_sale(kwargs["timestamp"], credit, kwargs["before"].symbol)

    def _add_claim(self, amount, pay_date, symbol, kind):
        if pay_date is None and self._claim_value == "zero":
            amount = 0.0
        self.capital += amount
        self._cash_receivables.append({"date": pay_date, "amount": amount, "symbol": symbol, "kind": kind})

    def prepare_market_data(self, data_map):
        data_map = super().prepare_market_data(data_map)
        if self.cash_account_enabled:
            expected_market = "hk" if self.hk_cash_account else "us"
            if getattr(self, "market", "us") != expected_market:
                raise ValueError("cash contract does not match execution market")
            for symbol, frame in data_map.items():
                if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
                    raise ValueError(f"duplicate or unsorted bars: {symbol}")
        return data_map

    def before_rebalance_bar(self, timestamp, data_map, codes):
        if not self.cash_account_enabled:
            return super().before_rebalance_bar(timestamp, data_map, codes)
        # At the open only previous-session holdings receive today's entitlement.
        while self._event_cursor < len(self._cash_events) and pd.Timestamp(self._cash_events[self._event_cursor]["date"]) <= timestamp:
            event = self._cash_events[self._event_cursor]
            self._event_cursor += 1
            symbol = event["symbol"]
            pos = self.positions.get(symbol)
            if event["kind"] in {"merger", "unsupported"}:
                self._terminated.add(symbol)
            if pos is None:
                continue
            kind = event["kind"]
            if self.hk_cash_account and kind != "dividend":
                raise ValueError(f"UNSUPPORTED_HK_CORPORATE_ACTION:{symbol}:{event['date']}:{kind}")
            if kind == "unsupported":
                raise ValueError(f"UNRESOLVED_MATERIAL_ACTION:{symbol}:{event['date']}:{event.get('reason', '')}")
            record = {**event, "processed_session": str(timestamp.date()), "held_size": pos.size}
            self._action_journal.append(record)
            if kind == "dividend":
                self._add_claim(pos.size * float(event["amount"]), event.get("pay_date"), symbol, kind)
            elif kind == "split":
                ratio = float(event["ratio"])
                # Preserve native cost basis, and liquidate fractional cash-in-lieu
                # under an explicit modeled opening-price assumption.
                qty = pos.size * ratio
                self.positions[symbol] = replace(pos, size=qty, entry_price=pos.entry_price / ratio)
                fractional = qty - math.floor(qty + 1e-9)
                if fractional > 1e-8:
                    if symbol not in data_map or timestamp not in data_map[symbol].index:
                        raise ValueError(f"missing cash-in-lieu quote: {symbol}")
                    price = self.apply_slippage(float(data_map[symbol].loc[timestamp, "open"]), -1)
                    fee = self.calc_commission(fractional, price, 1, False)
                    self.positions[symbol] = replace(self.positions[symbol], size=qty - fractional)
                    self._add_claim(fractional * price - fee, self._settlement_date(timestamp), symbol, "modeled_fractional_cash")
                    record.update(fractional_size=fractional, modeled_fractional_price=price, modeled_fractional_fee=fee)
            elif kind in {"distribution", "merger"}:
                if kind == "merger":
                    del self.positions[symbol]
                child = event.get("child")
                if child:
                    if child not in data_map or timestamp not in data_map[child].index:
                        raise ValueError(f"missing successor/distribution quote:{symbol}:{child}")
                    # Delivery by the effective session is a declared research
                    # assumption, not a verified custody transfer.
                    qty = pos.size * float(event["ratio"])
                    existing = self.positions.get(child)
                    size = qty + (existing.size if existing else 0)
                    basis = (pos.entry_price * pos.size if kind == "merger" else 0) + (existing.entry_price * existing.size if existing else 0)
                    self.positions[child] = replace(existing or pos, symbol=child, size=size, entry_price=basis / size, entry_commission=0)
                    # An unselected delivered sleeve is liquidated next session.
                    pending = self._pending_child_sales.get(child)
                    self._pending_child_sales[child] = {"date": timestamp, "size": qty + (pending["size"] if pending else 0)}
                if float(event.get("amount", 0)):
                    self._add_claim(pos.size * float(event["amount"]), event.get("pay_date"), symbol, kind)
        for symbol, delivery in list(self._pending_child_sales.items()):
            if timestamp <= delivery["date"]:
                continue
            if symbol in self.positions:
                frame = data_map.get(symbol)
                if frame is None or timestamp not in frame.index:
                    raise ValueError(f"missing delivered-share liquidation quote:{symbol}")
                price = self.apply_slippage(float(frame.loc[timestamp, "open"]), -1)
                pos = self.positions[symbol]
                qty = delivery["size"]
                if qty >= pos.size - 1e-9:
                    self._close_position(symbol, price, timestamp, "modeled_delivered_share_sale")
                else:
                    from backtest.engines.base import _ReductionOrder
                    order = _ReductionOrder(pos, pos.size - qty, price,
                        qty * pos.entry_price, qty * (price - pos.entry_price),
                        self.calc_commission(qty, price, 1, False))
                    self._execute_partial_reduction(order, timestamp)
            del self._pending_child_sales[symbol]
        for symbol, pos in self.positions.items():
            if pos.direction != 1 or pos.leverage != 1:
                raise ValueError("cash contract forbids short or leveraged holdings")
            if symbol not in data_map or timestamp not in data_map[symbol].index:
                raise ValueError(f"MISSING_HELD_SECURITY_BAR:{symbol}:{timestamp.date()}")
        if self.available_cash(timestamp) < -1e-6:
            raise ValueError("negative settled cash")
        return super().before_rebalance_bar(timestamp, data_map, codes)

    def after_rebalance_bar(self, timestamp, data_map, codes):
        stop = super().after_rebalance_bar(timestamp, data_map, codes)
        if self.cash_account_enabled:
            if self.available_cash(timestamp) < -1e-6:
                raise ValueError("native fills overspent settled cash")
            self._cash_journal.append({"date": str(timestamp.date()), "capital_including_claims": self.capital,
                                      "available_cash": self.available_cash(timestamp),
                                      "unavailable_claims": self.capital - self.available_cash(timestamp)})
        return stop

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.cash_account_enabled:
            out = Path(run_dir) / "artifacts"
            for name, rows in (("cash_account_journal", self._cash_journal), ("corporate_action_journal", self._action_journal), ("cash_receivables", self._cash_receivables)):
                (out / f"{name}.json").write_text(json.dumps(rows, indent=2, allow_nan=False))
