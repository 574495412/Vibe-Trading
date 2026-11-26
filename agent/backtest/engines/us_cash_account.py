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

from backtest.engines.cash_rebalance_retry import CashRebalanceRetryMixin
from backtest.engines.timed_dividends import TimedDividends


class USCashAccountMixin(CashRebalanceRetryMixin):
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
        day_successor = config.get('us_cash_day_successor_retirement', False)
        if (type(day_successor) is not bool or (day_successor and (
                not self.us_cash_account or config.get('us_cash_day_orders') is not True
                or config.get('us_cash_day_units', False)
                or config.get('position_adjustment', 'hold') != 'hold'
                or config.get('rebalance_mask') is not None))):
            raise ValueError('Day successor retirement requires explicit non-unit US cash day orders without a rebalance mask')
        self.us_cash_day_successor_retirement = day_successor
        prefix = "hk" if self.hk_cash_account else "us"
        self._cash_receivables = []
        self._cash_journal = []
        self._contingent_merger_claims = []
        self._known_cash_merger_claims = []
        self._known_mixed_merger_cash_claims = []
        self._stock_merger_cil_entitlements = []
        self._stock_distribution_cil_entitlements = []
        self._stock_successor_entitlements = []
        self._known_cash_merger_ids = set()
        self._action_journal = []
        self._event_cursor = 0
        self._pending_child_sales = {}
        self._pending_close_successors = []
        self._terminated = set()
        self._settlement_days = pd.DatetimeIndex(config.get(f"{prefix}_settlement_dates", []))
        self._cash_events = sorted(config.get(f"{prefix}_corporate_actions", []), key=lambda e: (e["date"], e.get("priority", 1), e["symbol"]))
        self._claim_value = config.get(f"{prefix}_unknown_cash_claim_value", "gross")
        self._bonus_claim_value = config.get("hk_bonus_claim_value", self._claim_value)
        if self._bonus_claim_value not in {"gross", "zero"}:
            raise ValueError("hk_bonus_claim_value must be gross or zero")
        self._bonus_claims = []
        self._bonus_claim_journal = []
        self.hk_dividend_contract = config.get("hk_dividend_contract", "legacy")
        if not isinstance(self.hk_dividend_contract, str) or self.hk_dividend_contract not in {"legacy", "timed_v1"}:
            raise ValueError("hk_dividend_contract must be legacy or timed_v1")
        if self.hk_dividend_contract == "timed_v1" and not self.hk_cash_account:
            raise ValueError("timed dividends require native HK cash accounting")
        if self.hk_dividend_contract == "legacy" and ("hk_dividend_fx_observations" in config or "hk_dividend_fx_max_age_days" in config):
            raise ValueError("dividend FX fields require the explicit timed_v1 contract")
        self._timed_dividends = (TimedDividends(self._cash_events,
            config.get("hk_dividend_fx_observations", []), config.get("hk_dividend_fx_max_age_days", 10))
            if self.hk_dividend_contract == "timed_v1" else None)
        self._timed_dividend_claims = []
        self._timed_dividend_journal = []
        self._suspensions = config.get("hk_suspensions", [])
        self._halt_mark = config.get("hk_suspension_valuation", "last")
        self._suspension_journal = []
        if self._suspensions and not self.hk_cash_account:
            raise ValueError("suspension contracts require HK cash accounting")
        if self._halt_mark not in {"last", "zero"}:
            raise ValueError("hk_suspension_valuation must be last or zero")
        for halt in self._suspensions:
            for name in ("symbol", "start", "notice_date", "last_trade_date", "source"):
                if not halt.get(name):
                    raise ValueError("incomplete evidenced suspension contract")
            if not (halt["last_trade_date"] < halt["start"] and halt["notice_date"] <= halt["start"]):
                raise ValueError("invalid suspension announcement clock")
            if halt.get("resume") and not (halt["resume"] > halt["start"] and
                    halt.get("resumption_notice_date", "9999") <= halt["resume"] and halt.get("resumption_source")):
                raise ValueError("invalid resumption announcement clock")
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
                if event["kind"] not in {"dividend", "split", "distribution", "merger", "unsupported", "bonus"}:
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
                if event["kind"] == "bonus":
                    if not self.hk_cash_account or event.get("hk_bonus_entitlement_contract") is not True:
                        raise ValueError("HK bonus requires an explicit unconfirmed entitlement contract")
                    for field in ("bonus_numerator", "bonus_denominator"):
                        value = event.get(field)
                        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                            raise ValueError("bonus ratio requires positive integer terms")
                    if (event.get("custody_status") != "unconfirmed" or event.get("custody_delivery_date")
                            or event.get("pay_date") or event.get("child")):
                        raise ValueError("unconfirmed bonus contract cannot invent delivery or cash")
                    if not (event.get("notice_date", "9999") <= event["date"] <= event.get("record_date", "")):
                        raise ValueError("invalid bonus announcement/entitlement clock")
                    if event.get("fractional_policy") != "reject_nonintegral":
                        raise ValueError("beneficial-holder fractional allocation is unconfirmed")
                    if (not event.get("dividends_from") or not event.get("rights_source")
                            or not event.get("rights_notice_date")
                            or not (event["date"] <= event["rights_notice_date"] < event["dividends_from"])):
                        raise ValueError("bonus dividend rights require later observed issuance evidence")
                    same_day = [e for e in self._cash_events if e["symbol"] == event["symbol"]
                                and e["date"] == event["date"] and e["kind"] in {"split", "bonus"}]
                    if len(same_day) != 1:
                        raise ValueError("duplicate bonus/split entitlement")
                if event.get("hk_cash_merger_contract"):
                    if (not self.hk_cash_account or event["kind"] != "merger" or event.get("child")
                            or float(event.get("amount", 0)) <= 0):
                        raise ValueError("HK cash merger requires an explicit positive cash-only entitlement")
                    if event.get("last_trade_date"):
                        if not (event.get("notice_date", "9999") <= event["last_trade_date"] < event["date"]):
                            raise ValueError("HK announced trading-stop clock is invalid")
                if event.get("us_contingent_merger_contract"):
                    from backtest.engines.contingent_merger import validate_contingent_merger
                    validate_contingent_merger(event, us_cash_account=self.us_cash_account)

        # Explicit opt-in contracts must also reject the wrong account mode;
        # absence/False preserves the existing behavior and artifact bytes.
        known_ids = set()
        for event in self._cash_events:
            if "successor_processing_phase" in event and not event.get("us_sourced_stock_successor_contract"):
                raise ValueError('Successor processing phase requires explicit sourced stock contract')
            flags = ['us_known_cash_merger_contract', 'us_known_mixed_merger_cash_contract', 'us_stock_merger_cil_contract',
                     'us_sourced_stock_successor_contract', 'us_stock_distribution_cil_contract']
            if not any(name in event for name in flags):
                continue
            for name in flags:
                if name in event and type(event[name]) is not bool:
                    raise ValueError(f'{name} must be boolean')
            if not any(event.get(name, False) for name in flags):
                continue
            if config.get('interval', '1D') != '1D':
                raise ValueError('known cash merger currently requires daily session labels')
            if event.get('us_stock_distribution_cil_contract'):
                from backtest.engines.stock_distribution_cil import validate_stock_distribution_cil
                validate_stock_distribution_cil(event, us_cash_account=self.us_cash_account,
                                                whole_shares=config.get('us_whole_shares') is True)
                days = self._settlement_days[self._settlement_days > pd.Timestamp(event['entitlement_close_date'])]
                if (pd.Timestamp(event['entitlement_close_date']) not in self._settlement_days
                        or not len(days) or days[0] != pd.Timestamp(event['date'])):
                    raise ValueError('Stock distribution must use the next supplied session after cum close')
            elif event.get('us_sourced_stock_successor_contract'):
                from backtest.engines.stock_successor import validate_stock_successor
                validate_stock_successor(event, us_cash_account=self.us_cash_account,
                                         whole_shares=config.get('us_whole_shares') is True)
                if day_successor and event.get('successor_processing_phase') != 'close':
                    raise ValueError('Day successor retirement currently supports sourced close recognition only')
                if event.get('successor_processing_phase') == 'close':
                    mask = config.get('rebalance_mask')
                    if not day_successor and (not isinstance(mask, list) or not mask or event['date'] in mask
                            or config.get('position_adjustment', 'rebalance') != 'rebalance'
                            or config.get('us_cash_day_orders', False) or config.get('equity_profit_guard', False)
                            or config.get('cash_rebalance_retry_sessions', 0)):
                        raise ValueError('Close successor requires an explicit rebalance calendar without event-day orders, guards or retries')
            elif event.get('us_stock_merger_cil_contract'):
                from backtest.engines.stock_merger_cil import validate_stock_merger_cil
                validate_stock_merger_cil(event, us_cash_account=self.us_cash_account,
                                          whole_shares=config.get('us_whole_shares') is True)
            elif event.get('us_known_mixed_merger_cash_contract'):
                from backtest.engines.known_mixed_merger_cash import validate_known_mixed_cash
                validate_known_mixed_cash(event, us_cash_account=self.us_cash_account)
            else:
                from backtest.engines.known_cash_merger import validate_known_cash_merger
                validate_known_cash_merger(event, us_cash_account=self.us_cash_account)
            identity = (event['stock_entitlement_id'] if event.get('us_sourced_stock_successor_contract')
                        else event['cash_entitlement_id'])
            siblings = [e for e in self._cash_events if e['symbol'] == event['symbol']
                        and e['date'] == event['date'] and (e['kind'] == 'merger'
                        or (event.get('us_stock_distribution_cil_contract') and e['kind'] in {'distribution','split','unsupported'}))]
            if identity in known_ids or len(siblings) != 1:
                raise ValueError('duplicate known cash merger entitlement')
            known_ids.add(identity)

    def _observed_halt(self, symbol, timestamp):
        if timestamp is None or not self.hk_cash_account:
            return None
        day = str(timestamp.date())
        for halt in self._suspensions:
            if halt["symbol"] != symbol or day < max(halt["start"], halt["notice_date"]):
                continue
            if (halt.get("resumption_notice_date", "9999") <= day and halt.get("resume", "9999") <= day):
                continue
            return halt
        return None

    def _safe_price(self, close_df, ts, symbol, fallback, **kwargs):
        mark = super()._safe_price(close_df, ts, symbol, fallback, **kwargs)
        halt = self._observed_halt(symbol, ts)
        if halt:
            frame = getattr(self, "_capacity_frames", {}).get(symbol)
            last = pd.Timestamp(halt["last_trade_date"])
            if frame is None or last not in frame.index:
                raise ValueError(f"MISSING_SUSPENSION_LAST_TRADE:{symbol}")
            return 0.0 if self._halt_mark == "zero" else float(frame.loc[last, "close"])
        return mark

    def valuation_open_for_symbol(self, symbol, timestamp, bar):
        if self._observed_halt(symbol, timestamp):
            return float("nan")
        return super().valuation_open_for_symbol(symbol, timestamp, bar)

    def _announced_cash_merger_halt(self, symbol, timestamp, data_map):
        """An evidenced pre-merger stop permits valuation, never fabricated quotes."""
        if not self.hk_cash_account:
            return False
        day = str(timestamp.date())
        for event in self._cash_events:
            if (event["symbol"] == symbol and event.get("hk_cash_merger_contract")
                    and event.get("last_trade_date", "9999") < day < event["date"]
                    and event.get("notice_date", "9999") <= day):
                frame = data_map.get(symbol)
                before = frame.loc[frame.index < timestamp] if frame is not None else None
                return before is not None and len(before) > 0 and str(before.index[-1].date()) == event["last_trade_date"]
        return False

    def can_liquidate_at_end(self, symbol, timestamp):
        if self.cash_account_enabled:
            if self._observed_halt(symbol, timestamp):
                raise ValueError(f"UNLIQUIDATED_TERMINAL_SUSPENSION:{symbol}")
            pending = self._pending_child_sales.get(symbol)
            if pending and timestamp <= pending["date"]:
                raise ValueError(f"UNDELIVERED_TERMINAL_SECURITY:{symbol}")
            if self._announced_cash_merger_halt(symbol, timestamp, getattr(self, "_capacity_frames", {})):
                raise ValueError(f"UNTRADEABLE_TERMINAL_MERGER_SECURITY:{symbol}")
        return super().can_liquidate_at_end(symbol, timestamp)

    def funded_rebalance_state_extras(self, timestamp):
        extras = super().funded_rebalance_state_extras(timestamp)
        if self.cash_account_enabled and self._pending_child_sales:
            extras['modeled_pending_child_sales'] = {
                symbol: {'date': str(delivery['date'].date()), 'size': float(delivery['size'])}
                for symbol, delivery in self._pending_child_sales.items()}
        return extras

    def available_cash(self, timestamp):
        if not self.cash_account_enabled:
            return super().available_cash(timestamp)
        return self.capital - sum(r["amount"] for r in self._cash_receivables
                                  if r["date"] is None or timestamp <= pd.Timestamp(r["date"]))

    def _bonus_dividend_quantity(self, symbol, timestamp):
        day = str(timestamp.date())
        return sum(c["quantity"] for c in self._bonus_claims if c["symbol"] == symbol
                   and c["dividends_from"] <= day and c["rights_notice_date"] < day)

    def _mark_bonus_claims(self, timestamp, data_map, field):
        """Mark unsold, noncash equity entitlements without releasing buying power."""
        for claim in self._bonus_claims:
            symbol = claim["symbol"]
            frame = data_map.get(symbol)
            if frame is None or timestamp not in frame.index:
                raise ValueError(f"MISSING_BONUS_CLAIM_QUOTE:{symbol}:{timestamp.date()}")
            price = float(frame.loc[timestamp, field])
            if not math.isfinite(price) or price <= 0:
                raise ValueError(f"INVALID_BONUS_CLAIM_QUOTE:{symbol}:{timestamp.date()}")
            receivable = self._cash_receivables[claim["receivable_index"]]
            amount = claim["quantity"] * price if self._bonus_claim_value == "gross" else 0.0
            self.capital += amount - receivable["amount"]
            receivable["amount"] = amount
            self._bonus_claim_journal.append({"date": str(timestamp.date()), "field": field,
                "symbol": symbol, "entitlement_date": claim["entitlement_date"], "quantity": claim["quantity"],
                "observed_price": price, "valuation": self._bonus_claim_value, "amount": amount,
                "spendable": False, "custody_status": "unconfirmed"})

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

    def _mark_timed_dividend_claim(self, claim, timestamp):
        if claim["settled"]:
            return
        mark = self._timed_dividends.mark(claim["dividend_id"], str(timestamp.date()), self._claim_value)
        receivable = self._cash_receivables[claim["receivable_index"]]
        amount = claim["quantity"] * mark["net_hkd_per_share"]
        delta = amount - receivable["amount"]
        if not math.isfinite(amount) or not math.isfinite(delta) or not math.isfinite(self.capital + delta):
            raise ValueError(f"NONFINITE_NATIVE_DIVIDEND_CLAIM:{claim['dividend_id']}")
        self.capital += delta
        receivable.update(amount=amount, date=mark["receivable_date"])
        claim["settled"] = mark["released"]
        self._timed_dividend_journal.append({**mark, "symbol": claim["symbol"],
            "quantity": claim["quantity"], "amount_hkd": amount, "capital_delta_hkd": delta,
            "receivable_index": claim["receivable_index"]})

    def _add_timed_dividend_claim(self, event, quantity, timestamp):
        if quantity <= 0:
            return
        claim = {"dividend_id": event["dividend_id"], "symbol": event["symbol"], "quantity": quantity,
                 "receivable_index": len(self._cash_receivables), "settled": False}
        self._cash_receivables.append({"date": None, "amount": 0.0, "symbol": event["symbol"],
                                      "kind": "dividend", "dividend_id": event["dividend_id"]})
        self._timed_dividend_claims.append(claim)
        self._mark_timed_dividend_claim(claim, timestamp)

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
        for claim in self._timed_dividend_claims:
            self._mark_timed_dividend_claim(claim, timestamp)
        # At the open only previous-session holdings receive today's entitlement.
        while self._event_cursor < len(self._cash_events) and pd.Timestamp(self._cash_events[self._event_cursor]["date"]) <= timestamp:
            event = self._cash_events[self._event_cursor]
            self._event_cursor += 1
            symbol = event["symbol"]
            pos = self.positions.get(symbol)
            pending_quantity = sum(c["quantity"] for c in self._bonus_claims if c["symbol"] == symbol)
            if event["kind"] == "merger" or (event["kind"] == "unsupported" and event.get("terminal", True)):
                self._terminated.add(symbol)
            if pos is None and pending_quantity == 0:
                continue
            kind = event["kind"]
            if pending_quantity and kind != "dividend":
                raise ValueError(f"UNSUPPORTED_PENDING_BONUS_ACTION:{symbol}:{event['date']}:{kind}")
            if self.hk_cash_account and kind not in {"dividend", "bonus"} and not event.get("hk_cash_merger_contract"):
                raise ValueError(f"UNSUPPORTED_HK_CORPORATE_ACTION:{symbol}:{event['date']}:{kind}")
            if kind == "unsupported":
                raise ValueError(f"UNRESOLVED_MATERIAL_ACTION:{symbol}:{event['date']}:{event.get('reason', '')}")
            held_size = pos.size if pos else 0.0
            if event.get('us_sourced_stock_successor_contract') and event.get('successor_processing_phase') == 'close':
                # No close price or entitlement is available to opening orders.
                # The opt-in contract forbids all planned orders on this day.
                if event['date'] != str(timestamp.date()):
                    raise ValueError('Close successor requires its exact processing session')
                self._pending_close_successors.append(event)
                continue
            record = {**event, "processed_session": str(timestamp.date()), "held_size": held_size}
            self._action_journal.append(record)
            if kind == "dividend":
                bonus_size = self._bonus_dividend_quantity(symbol, pd.Timestamp(event["date"]))
                record.update(bonus_claim_size=bonus_size, dividend_entitled_size=held_size + bonus_size)
                if self._timed_dividends is None:
                    self._add_claim((held_size + bonus_size) * float(event["amount"]), event.get("pay_date"), symbol, kind)
                else:
                    self._add_timed_dividend_claim(event, held_size + bonus_size, timestamp)
            elif kind == "bonus":
                quantity = held_size * event["bonus_numerator"] / event["bonus_denominator"]
                if abs(quantity - round(quantity)) > 1e-8:
                    raise ValueError(f"UNKNOWN_BONUS_FRACTIONAL_ALLOCATION:{symbol}:{quantity}")
                quantity = float(round(quantity))
                record.update(bonus_quantity=quantity, tradable_bonus_quantity=0.0,
                              bonus_claim_value=self._bonus_claim_value, custody_status="unconfirmed")
                if quantity:
                    self._bonus_claims.append({"symbol": symbol, "quantity": quantity,
                        "entitlement_date": event["date"], "dividends_from": event["dividends_from"],
                        "rights_notice_date": event["rights_notice_date"], "source": event["source"],
                        "rights_source": event["rights_source"], "custody_status": "unconfirmed",
                        "receivable_index": len(self._cash_receivables)})
                    self._cash_receivables.append({"date": None, "amount": 0.0, "symbol": symbol,
                                                  "kind": "unconfirmed_bonus_equity"})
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
                mixed_claim = None
                cil_entitlement = None
                successor_entitlement = None
                distribution_entitlement = None
                if event.get('us_stock_distribution_cil_contract'):
                    from backtest.engines.stock_distribution_cil import stock_distribution_entitlement
                    identity = event['cash_entitlement_id']
                    if identity in self._known_cash_merger_ids:
                        raise ValueError('stock distribution already credited; inconsistent restored state')
                    pending = self._pending_child_sales.get(event['child'])
                    if pending and pending['date'] != timestamp:
                        raise ValueError('stock distribution cannot overlap a different pending delivery session')
                    frame = data_map.get(event['child'])
                    if frame is None or timestamp not in frame.index:
                        raise ValueError(f'missing stock distribution child quote:{symbol}:{event["child"]}')
                    quote = {name: float(frame.loc[timestamp, name]) for name in ['open','high','low','close']}
                    distribution_entitlement = stock_distribution_entitlement(event, pos.size, str(timestamp.date()), quote, self._claim_value)
                    cil_entitlement = distribution_entitlement
                    if not math.isfinite(self.capital + cil_entitlement['scenario_mark']):
                        raise ValueError('nonfinite stock distribution CIL account capital')
                if event.get('us_sourced_stock_successor_contract'):
                    from backtest.engines.stock_successor import stock_successor_entitlement
                    successor_id = event['stock_entitlement_id']
                    if successor_id in self._known_cash_merger_ids:
                        raise ValueError('stock successor already credited; inconsistent restored state')
                    frame = data_map.get(event['child'])
                    if frame is None or timestamp not in frame.index:
                        raise ValueError(f'missing sourced successor quote:{symbol}:{event["child"]}')
                    quote = {name: float(frame.loc[timestamp, name]) for name in ['open','high','low','close']}
                    successor_entitlement = stock_successor_entitlement(event,pos.size,str(timestamp.date()),quote)
                if event.get('us_stock_merger_cil_contract'):
                    from backtest.engines.stock_merger_cil import stock_merger_entitlement
                    identity = event['cash_entitlement_id']
                    if identity in self._known_cash_merger_ids:
                        raise ValueError('stock merger entitlement already credited; inconsistent restored state')
                    child = event['child']
                    frame = data_map.get(child)
                    if frame is None or timestamp not in frame.index:
                        raise ValueError(f'missing stock merger successor quote:{symbol}:{child}')
                    quote = {name: float(frame.loc[timestamp, name]) for name in ['open','high','low','close']}
                    cil_entitlement = stock_merger_entitlement(event, pos.size, str(timestamp.date()), quote, self._claim_value)
                    if not math.isfinite(self.capital + cil_entitlement['scenario_mark']):
                        raise ValueError('nonfinite stock merger CIL account capital')
                if event.get('us_known_mixed_merger_cash_contract'):
                    from backtest.engines.known_mixed_merger_cash import entitlement
                    identity = event['cash_entitlement_id']
                    if identity in self._known_cash_merger_ids:
                        raise ValueError('known mixed cash already credited; inconsistent restored state')
                    mixed_claim = entitlement(event, pos.size, str(timestamp.date()))
                    child = event['child']
                    frame = data_map.get(child)
                    if frame is None or timestamp not in frame.index:
                        raise ValueError(f'missing mixed-merger child quote:{symbol}:{child}')
                    quote = {name: float(frame.loc[timestamp, name]) for name in ['open', 'high', 'low', 'close']}
                    if (any(not math.isfinite(value) or value <= 0 for value in quote.values())
                            or quote['high'] < max(quote['open'], quote['low'], quote['close'])
                            or quote['low'] > min(quote['open'], quote['high'], quote['close'])):
                        raise ValueError(f'invalid mixed-merger child quote:{symbol}:{child}')
                    if not math.isfinite(self.capital + mixed_claim['principal_amount']):
                        raise ValueError('nonfinite mixed-merger account capital')
                if event.get('us_known_cash_merger_contract'):
                    from backtest.engines.known_cash_merger import entitlement
                    identity = event['cash_entitlement_id']
                    if identity in self._known_cash_merger_ids:
                        raise ValueError('known cash merger already credited; inconsistent restored state')
                    claim = entitlement(event, pos.size, str(timestamp.date()))
                    if not math.isfinite(self.capital + claim['principal_amount']):
                        raise ValueError('nonfinite known cash merger account capital')
                    self._known_cash_merger_ids.add(identity)
                    self._known_cash_merger_claims.append(claim)
                    record['known_cash_entitlement'] = claim
                    del self.positions[symbol]
                    # A confirmed cash amount remains an asset independently
                    # of the legacy unknown-date valuation switch. It never
                    # funds another order until separate receipt evidence exists.
                    self.capital += claim['principal_amount']
                    self._cash_receivables.append({'date': None, 'amount': claim['principal_amount'],
                        'symbol': symbol, 'kind': 'known_merger_cash', 'cash_entitlement_id': identity})
                    continue
                if event.get("us_contingent_merger_contract"):
                    from backtest.engines.contingent_merger import entitlement
                    claim = entitlement(event, pos.size, str(timestamp.date()))
                    self._contingent_merger_claims.append(claim)
                    record.update(contingent_entitlement=claim)
                    del self.positions[symbol]
                    # Contractual cash is a known receivable even if payment
                    # timing is unknown. Neither component funds later orders.
                    for claim_kind, amount in (("known_merger_cash", claim["cash_entitlement"]),
                                               ("nontransferable_contingent_right", claim["right_scenario_value"])):
                        self.capital += amount
                        self._cash_receivables.append({"date": None, "amount": amount, "symbol": symbol,
                                                       "kind": claim_kind, "rights_id": claim["rights_id"]})
                    continue
                if kind == "merger":
                    del self.positions[symbol]
                child = event.get("child")
                if child and (cil_entitlement is None or cil_entitlement['whole_child_quantity']):
                    if child not in data_map or timestamp not in data_map[child].index:
                        raise ValueError(f"missing successor/distribution quote:{symbol}:{child}")
                    # Delivery by the effective session is a declared research
                    # assumption, not a verified custody transfer.
                    qty = pos.size * float(event["ratio"]) if cil_entitlement is None else cil_entitlement['whole_child_quantity']
                    existing = self.positions.get(child)
                    size = qty + (existing.size if existing else 0)
                    parent_basis = pos.entry_price * pos.size if kind == "merger" else 0
                    if cil_entitlement is not None:
                        parent_basis *= cil_entitlement['whole_basis_fraction']
                    basis = parent_basis + (existing.entry_price * existing.size if existing else 0)
                    self.positions[child] = replace(existing or pos, symbol=child, size=size, entry_price=basis / size, entry_commission=0)
                    if distribution_entitlement is not None:
                        self.positions[child] = replace(self.positions[child], entry_commission=existing.entry_commission if existing else 0)
                        if existing is None:
                            self.positions[child] = replace(self.positions[child], entry_time=timestamp,
                                entry_bar_idx=self._bar_idx, open_price=None, open_size=None)
                    # An unselected delivered sleeve is liquidated next session.
                    pending = self._pending_child_sales.get(child)
                    self._pending_child_sales[child] = {"date": timestamp, "size": qty + (pending["size"] if pending else 0)}
                    if distribution_entitlement is not None:
                        self._pending_child_sales[child]['reason'] = 'modeled_delivered_share_sale'
                if successor_entitlement is not None:
                    self._known_cash_merger_ids.add(successor_id)
                    self._stock_successor_entitlements.append(successor_entitlement)
                    record['stock_successor_entitlement'] = successor_entitlement
                if cil_entitlement is not None:
                    self._known_cash_merger_ids.add(identity)
                    if distribution_entitlement is not None:
                        self._stock_distribution_cil_entitlements.append(cil_entitlement)
                        record['stock_distribution_entitlement'] = cil_entitlement
                    else:
                        self._stock_merger_cil_entitlements.append(cil_entitlement)
                        record['stock_merger_entitlement'] = cil_entitlement
                    if cil_entitlement['fractional_share_equivalent']:
                        # The exchange agent, not this simulated account, sells
                        # the pooled fraction. Never create a fractional fill or
                        # apply settlement to the unknown agent sale proceeds.
                        self.capital += cil_entitlement['scenario_mark']
                        self._cash_receivables.append({'date': None, 'amount': cil_entitlement['scenario_mark'],
                            'symbol': symbol, 'kind': ('stock_distribution_cil_unknown' if distribution_entitlement is not None
                                                      else 'stock_merger_cil_unknown'), 'cash_entitlement_id': identity})
                elif mixed_claim is not None:
                    self._known_cash_merger_ids.add(identity)
                    self._known_mixed_merger_cash_claims.append(mixed_claim)
                    record['known_cash_entitlement'] = mixed_claim
                    self.capital += mixed_claim['principal_amount']
                    self._cash_receivables.append({'date': None, 'amount': mixed_claim['principal_amount'],
                        'symbol': symbol, 'kind': 'known_mixed_merger_cash', 'cash_entitlement_id': identity})
                elif float(event.get("amount", 0)):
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
                    if 'reason' in delivery:
                        self._execute_partial_reduction(order, timestamp, reason=delivery['reason'])
                    else:
                        self._execute_partial_reduction(order, timestamp)
            del self._pending_child_sales[symbol]
        for symbol, pos in self.positions.items():
            if pos.direction != 1 or pos.leverage != 1:
                raise ValueError("cash contract forbids short or leveraged holdings")
            halt = self._observed_halt(symbol, timestamp)
            if halt:
                frame = data_map.get(symbol)
                last = pd.Timestamp(halt["last_trade_date"])
                if frame is None or last not in frame.index:
                    raise ValueError(f"MISSING_SUSPENSION_LAST_TRADE:{symbol}")
                if timestamp in frame.index and float(frame.loc[timestamp].get("volume", 0)) > 0:
                    raise ValueError(f"CONFLICTING_SUSPENSION_TRADE:{symbol}:{timestamp.date()}")
                self._suspension_journal.append({"date": str(timestamp.date()), "symbol": symbol,
                    "size": pos.size, "mark": 0.0 if self._halt_mark == "zero" else float(frame.loc[last, "close"]),
                    "valuation": self._halt_mark, "last_trade_date": halt["last_trade_date"]})
                continue
            if symbol not in data_map or timestamp not in data_map[symbol].index:
                if any(e['symbol'] == symbol and e['date'] == str(timestamp.date()) for e in self._pending_close_successors):
                    continue
                if self._announced_cash_merger_halt(symbol, timestamp, data_map):
                    continue
                raise ValueError(f"MISSING_HELD_SECURITY_BAR:{symbol}:{timestamp.date()}")
        self._mark_bonus_claims(timestamp, data_map, "open")
        if self.available_cash(timestamp) < -1e-6:
            raise ValueError("negative settled cash")
        return super().before_rebalance_bar(timestamp, data_map, codes)

    def after_rebalance_bar(self, timestamp, data_map, codes):
        stop = super().after_rebalance_bar(timestamp, data_map, codes)
        if self.cash_account_enabled:
            self._apply_close_successors(timestamp, data_map)
            self._mark_bonus_claims(timestamp, data_map, "close")
            if self.available_cash(timestamp) < -1e-6:
                raise ValueError("native fills overspent settled cash")
            self._cash_journal.append({"date": str(timestamp.date()), "capital_including_claims": self.capital,
                                      "available_cash": self.available_cash(timestamp),
                                      "unavailable_claims": self.capital - self.available_cash(timestamp)})
        return stop

    def _apply_close_successors(self, timestamp, data_map):
        """Recognize whole-stock rights at completed close; no cash or fills."""
        from backtest.engines.stock_successor import stock_successor_entitlement
        for event in list(self._pending_close_successors):
            if event['date'] != str(timestamp.date()):
                raise ValueError('Pending close successor cannot drift to another session')
            parent, child = event['symbol'], event['child']
            if any(fill.timestamp == timestamp and (not self.us_cash_day_successor_retirement
                    or fill.symbol in {parent, child}) for fill in self.fill_records):
                raise ValueError('Close successor cannot overlap event-day fills')
            pos = self.positions.get(parent)
            if pos is None:
                raise ValueError('Pending close successor lost its original holding')
            identity = event['stock_entitlement_id']
            if identity in self._known_cash_merger_ids:
                raise ValueError('Stock successor already credited')
            frame = data_map.get(child)
            if frame is None or timestamp not in frame.index:
                raise ValueError('Missing completed-close successor quote:' + child)
            quote = {name: float(frame.loc[timestamp, name]) for name in ['open', 'high', 'low', 'close']}
            entitlement = stock_successor_entitlement(event, pos.size, str(timestamp.date()), quote)
            pending = self._pending_child_sales.get(child)
            if pending and pending['date'] != timestamp:
                raise ValueError('Close successor cannot overlap a different pending delivery session')
            existing = self.positions.get(child)
            retirement = (self._prepare_day_successor_retirement(event, pos)
                          if self.us_cash_day_successor_retirement else None)
            quantity = pos.size
            size = quantity + (existing.size if existing else 0)
            basis = pos.entry_price * quantity + (existing.entry_price * existing.size if existing else 0)
            received = replace(existing or pos, symbol=child, size=size, entry_price=basis / size, entry_commission=0)
            # All validation precedes mutations; retain unrelated child holdings.
            del self.positions[parent]
            self.positions[child] = received
            self._pending_child_sales[child] = {'date': timestamp, 'size': quantity + (pending['size'] if pending else 0)}
            self._known_cash_merger_ids.add(identity)
            self._stock_successor_entitlements.append(entitlement)
            self._action_journal.append({**event, 'processed_session': str(timestamp.date()),
                'held_size': quantity, 'stock_successor_entitlement': entitlement})
            self._pending_close_successors.remove(event)
            if self.us_cash_day_successor_retirement:
                self._finish_day_successor_retirement(event, retirement, timestamp)

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.cash_account_enabled:
            out = Path(run_dir) / "artifacts"
            for name, rows in (("cash_account_journal", self._cash_journal), ("corporate_action_journal", self._action_journal), ("cash_receivables", self._cash_receivables), ("suspension_journal", self._suspension_journal), ("bonus_claims", self._bonus_claims), ("bonus_claim_journal", self._bonus_claim_journal)):
                (out / f"{name}.json").write_text(json.dumps(rows, indent=2, allow_nan=False))
            if self.cash_rebalance_retry_sessions:
                (out / "cash_rebalance_retry.json").write_text(json.dumps(self._cash_retry_journal, indent=2, allow_nan=False))
            if self._contingent_merger_claims:
                (out / "contingent_merger_claims.json").write_text(json.dumps(self._contingent_merger_claims, indent=2, allow_nan=False))
            if self._known_cash_merger_claims:
                (out / "known_cash_merger_claims.json").write_text(json.dumps(self._known_cash_merger_claims, indent=2, allow_nan=False))
            if self._known_mixed_merger_cash_claims:
                (out / "known_mixed_merger_cash_claims.json").write_text(json.dumps(self._known_mixed_merger_cash_claims, indent=2, allow_nan=False))
            if self._stock_merger_cil_entitlements:
                (out / "stock_merger_cil_entitlements.json").write_text(json.dumps(self._stock_merger_cil_entitlements, indent=2, allow_nan=False))
            if self._stock_distribution_cil_entitlements:
                (out / "stock_distribution_cil_entitlements.json").write_text(json.dumps(self._stock_distribution_cil_entitlements, indent=2, allow_nan=False))
            if self._stock_successor_entitlements:
                (out / "stock_successor_entitlements.json").write_text(json.dumps(self._stock_successor_entitlements, indent=2, allow_nan=False))
            if self._timed_dividends is not None:
                (out / "timed_dividend_claims.json").write_text(json.dumps(self._timed_dividend_claims, indent=2, allow_nan=False))
                (out / "timed_dividend_journal.json").write_text(json.dumps(self._timed_dividend_journal, indent=2, allow_nan=False))
