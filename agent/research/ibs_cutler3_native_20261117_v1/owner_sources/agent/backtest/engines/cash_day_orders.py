"""Opt-in native US cash day orders planned after completed daily bars.

Supported SignalEngine interface: plan_cash_day_orders(bars, state, timestamp).
Every request expires on the next master session. Native commits retain cash,
whole shares, settlement, actions, capacity, fills and terminal accounting.
Daily touch matching is a research assumption, not an order-book certificate.
"""
from copy import deepcopy
from fractions import Fraction
import json
import math
import gzip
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
        split_rebase = config.get('us_cash_day_split_rebase', False)
        if type(split_rebase) is not bool or (split_rebase and not enabled):
            raise ValueError('us_cash_day_split_rebase requires boolean opt-in day orders')
        self.us_cash_day_split_rebase = split_rebase
        integral = config.get('us_cash_day_integral_entitlement_rebase', False)
        if type(integral) is not bool or (integral and not split_rebase):
            raise ValueError('us_cash_day_integral_entitlement_rebase requires split_rebase')
        self.us_cash_day_integral_entitlement_rebase = integral
        self._day_rebased_symbols = set()
        self._day_pending = []
        self._day_seen_ids = set()
        self._day_campaigns = {}
        self._day_journal = []
        self._day_fee_context = None
        self._day_active_order = None
        self._day_successor_owned = {}
        units = config.get('us_cash_day_units', False)
        if type(units) is not bool or (units and (not enabled or split_rebase)):
            raise ValueError('us_cash_day_units requires day orders without split_rebase')
        self._day_units = None
        compact_units = config.get('us_cash_unit_compact_journal', False)
        gzip_units = config.get('us_cash_unit_journal_gzip', False)
        if any(type(v)is not bool for v in [compact_units,gzip_units]) or ((compact_units or gzip_units)and not units):
            raise ValueError('Native unit journal options require boolean opt-in unit mode')
        self._day_unit_journal_gzip = gzip_units
        unit_limits = config.get('us_cash_unit_limits')
        unit_split = config.get('us_cash_unit_split_rebase', False)
        unit_cash_merger = config.get('us_cash_unit_known_cash_merger_retirement', False)
        if type(unit_cash_merger)is not bool or (unit_cash_merger and not units):
            raise ValueError('Known cash merger unit retirement requires boolean opt-in unit mode')
        if type(unit_split) is not bool or ((unit_limits is not None or unit_split) and not units):
            raise ValueError('Native unit limits/split rebase require unit mode')
        if units:
            from backtest.engines.cash_unit_orders import CashUnitOrders
            self._day_units = CashUnitOrders(self, limits=unit_limits, split_rebase=unit_split, compact=compact_units,
                cash_merger_retirement=unit_cash_merger)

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

    def _close_position(self, symbol, exit_price, exit_time, reason):
        result = super()._close_position(symbol, exit_price, exit_time, reason)
        if self.us_cash_day_successor_retirement and symbol not in self.positions:
            self._day_successor_owned.pop(symbol, None)
        if getattr(self, '_day_units', None) is not None:
            self._day_units.on_native_close(symbol, exit_time, reason)
        return result

    def _day_close_successor_event(self, symbol, timestamp):
        if not self.us_cash_day_successor_retirement:
            return None
        return next((event for event in self._cash_events
            if event.get('us_sourced_stock_successor_contract')
            and event.get('successor_processing_phase') == 'close'
            and event['date'] == str(timestamp.date())
            and symbol in {event['symbol'], event['child']}), None)

    def _prepare_day_successor_retirement(self, event, position):
        """Validate campaign ownership before the native stock conversion."""
        campaign = self._day_campaigns.get(event['symbol'])
        if campaign is None or campaign['entry_time'] != position.entry_time.isoformat():
            raise ValueError('Close successor requires the actual funded parent day campaign')
        child = event['child']
        existing = self.positions.get(child)
        if existing is not None:
            pending = self._pending_child_sales.get(child)
            owned = self._day_successor_owned.get(child)
            if (owned != existing.size or pending is None or pending['size'] != owned
                    or child in self._day_campaigns):
                raise ValueError('Day successor cannot mix with discretionary child holdings')
        return deepcopy(campaign)

    def _finish_day_successor_retirement(self, event, campaign, timestamp):
        self._day_campaigns.pop(event['symbol'])
        self._day_successor_owned[event['child']] = self._pending_child_sales[event['child']]['size']
        self._day_journal.append(dict(event='retire_sourced_successor_campaign', date=str(timestamp.date()),
            symbol=event['symbol'], child=event['child'], campaign=campaign,
            stock_entitlement_id=event['stock_entitlement_id'],
            engine_owned_child_size=self._day_successor_owned[event['child']], cash_created=0.))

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
        if symbol in self._day_rebased_symbols:
            return False
        return any(e["symbol"] == symbol and e["kind"] not in {"dividend", "cash_dividend"}
                   and e["date"] == str(timestamp.date()) for e in self._cash_events)

    def _rebase_day_split_campaigns(self, timestamp):
        """Opt-in, declared price fields only;native cash owner already split shares."""
        self._day_rebased_symbols = set()
        if not self.us_cash_day_split_rebase:
            return
        # Historical plan records retain the terms known at their own close.
        # Only the execution-session copy receives the split transformation.
        self._day_pending = deepcopy(self._day_pending)
        for symbol, pos in self.positions.items():
            events = [e for e in self._cash_events if e['symbol'] == symbol
                      and e['kind'] not in {'dividend', 'cash_dividend'}
                      and e['date'] == str(timestamp.date())]
            if not events:
                continue
            campaign = self._day_campaigns.get(symbol)
            if (len(events) != 1 or events[0]['kind'] != 'split' or not campaign
                    or not campaign.get('unit_price_fields')):
                raise ValueError(f'UNKNOWN_DAY_ORDER_ACTION_UNITS:{symbol}:{timestamp}')
            ratio = float(events[0]['ratio'])
            if (not math.isfinite(ratio) or ratio < 1
                    or (not ratio.is_integer() and not self.us_cash_day_integral_entitlement_rebase)):
                raise ValueError(f'UNKNOWN_DAY_ORDER_ACTION_UNITS:{symbol}:{timestamp}')
            old_quantity=campaign['last_size']
            exact=Fraction(str(old_quantity))*Fraction(str(ratio))
            if (not float(old_quantity).is_integer() or exact.denominator!=1
                    or int(exact)!=pos.size):
                raise ValueError(f'UNKNOWN_DAY_ORDER_ACTION_UNITS:{symbol}:{timestamp}')
            for field in campaign['unit_price_fields']:
                campaign['metadata'][field] /= ratio
            for order in self._day_pending:
                if order['symbol'] != symbol:
                    continue
                order['quantity'] = int(pos.size)
                for field in ['price', 'protective_stop']:
                    if field in order:
                        order[field] /= ratio
            campaign['last_size'] = float(pos.size)
            self._day_rebased_symbols.add(symbol)
            self._day_journal.append(dict(event='split_rebase', date=str(timestamp.date()),
                symbol=symbol, ratio=ratio, actual_quantity=float(pos.size),
                unit_price_fields=list(campaign['unit_price_fields']), source=events[0].get('source')))

    def before_rebalance_bar(self, timestamp, data_map, codes):
        stopped = super().before_rebalance_bar(timestamp, data_map, codes)
        if not self.us_cash_day_orders or stopped:
            return stopped
        if self._day_units is not None:
            self._day_units.execute(timestamp)
            return stopped
        self._rebase_day_split_campaigns(timestamp)
        remaining = []
        # Market opens precede intraday touches. Sale proceeds remain locked by
        # the native cash account regardless of how same-day touches are sorted.
        pending = sorted(enumerate(self._day_pending), key=lambda p: (self._day_execution_priority(p[1], timestamp), p[0]))
        for _, order in pending:
            if not pd.Timestamp(order["observed_at"]) < timestamp:
                raise ValueError("Day orders cannot execute on their observation bar")
            symbol = order["symbol"]
            if self._day_close_successor_event(symbol, timestamp) is not None:
                self._day_journal.append(dict(event='cancel', date=str(timestamp.date()), order=order,
                    reason='sourced_close_successor_identity'))
                continue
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

    def _day_execution_priority(self, order, timestamp):
        if order['kind'] in {'buy_stop', 'sell_stop'}:
            frame = self._day_frames.get(order['symbol'])
            if frame is not None and timestamp in frame.index:
                try:
                    opening = float(frame.loc[timestamp, 'open'])
                    if math.isfinite(opening):
                        if order['kind'] == 'buy_stop' and opening >= order['price']:
                            return 1
                        if order['kind'] == 'sell_stop' and opening <= order['price']:
                            return 0
                except (TypeError, ValueError):
                    pass  # The owning matcher validates an executable bar.
            return 2
        return {'sell_open':0, 'buy_open':1}.get(order['kind'], 2)

    def _match_day_order(self, order, timestamp):
        symbol, kind = order["symbol"], order["kind"]
        pos = self.positions.get(symbol)
        record = dict(event="resolve", date=str(timestamp.date()), order=order, fill_count=0)
        self._day_journal.append(record)
        is_buy = kind in {'buy_limit', 'buy_open', 'buy_stop'}
        if not is_buy:
            campaign = self._day_campaigns.get(symbol)
            if pos is None or campaign is None or campaign["id"] != order["campaign_id"] or campaign["entry_time"] != pos.entry_time.isoformat():
                record["status"] = "cancel_campaign_changed"
                return
            if pos.size != order["quantity"]:
                raise ValueError("Day exit quantity changed without a compatible unit contract")
        elif pos is not None:
            record["status"] = "cancel_already_held"
            return
        bar = self._day_bar(symbol, timestamp, required=not is_buy)
        if bar is None:
            record["status"] = "expire_unknown_unheld_quote"
            return
        self._active_symbol = symbol
        if not self.can_execute(symbol, 1 if is_buy else 0, bar):
            if not is_buy:
                raise ValueError(f"UNKNOWN_DAY_ORDER_EXIT_BLOCKED:{symbol}:{timestamp}")
            record["status"] = "expire_market_rule"
            return
        o, low = float(bar["open"]), float(bar["low"])
        if kind in {"buy_limit", "sell_stop"} and low > order["price"]:
            record["status"] = "expire_untouched"
            return
        if kind == 'buy_stop' and float(bar['high']) < order['price']:
            record['status'] = 'expire_untouched'
            return
        raw = (max(o, order['price']) if kind == 'buy_stop' else
               min(o, order["price"]) if kind in {"buy_limit", "sell_stop"} else
               float(bar["close"] if kind == "sell_close" else o))
        self._day_active_order = order
        first = len(self.fill_records)
        try:
            if is_buy:
                reference = self.apply_slippage(raw, 1)
                price = min(reference, order["price"]) if kind == 'buy_limit' else reference
                self._day_fee_context = dict(cost_reference_price=reference) if kind == 'buy_limit' else None
                size = float(order["quantity"])
                stop = None
                if kind in {'buy_open', 'buy_stop'}:
                    stop = order.get('protective_stop')
                    if kind == 'buy_stop' and 'protective_distance' in order:
                        stop = price - order['protective_distance']
                    if stop is not None and (raw <= stop or price <= stop):
                        record['status'] = 'expire_open_not_above_protective_stop'
                        return
                    if 'cash_budget' in order:
                        size = min(size, math.floor(order['cash_budget'] / price))
                    if 'risk_budget' in order:
                        size = min(size, math.floor(order['risk_budget'] / (price - stop)))
                    if size < 1:
                        record['status'] = 'expire_zero_budget_quantity'
                        return
                planned = _OpenOrder(symbol=symbol, direction=1, price=price, size=size, leverage=1.,
                    margin=self._calc_margin(symbol, size, price, 1.), commission=self.calc_commission(size, price, 1, True))
                fitted = [planned] if planned.cost <= self.available_cash(timestamp) + 1e-9 else self._fit_rebalance_opens([planned], [], timestamp)
                if kind == 'buy_stop':
                    ambiguous = bool(fitted) and stop is not None and low <= stop and o < order['price']
                    record.update(entry_at_open=o >= order['price'], entry_protective_stop=stop,
                                  intraday_stop_ordering=order['intraday_stop_ordering'],
                                  ambiguous_entry_stop=ambiguous)
                    if ambiguous and order['intraday_stop_ordering'] == 'reject':
                        record['status'] = 'unknown_intraday_entry_stop_ordering'
                        raise ValueError(f'UNKNOWN_DAY_STOP_ENTRY_ORDERING:{symbol}:{timestamp}')
                for candidate in fitted or []:
                    self._execute_open_order(candidate, timestamp)
                    self._day_campaigns[symbol] = dict(id=order["id"], entry_time=timestamp.isoformat(), metadata=deepcopy(order["metadata"]))
                    if order.get('unit_price_fields'):
                        self._day_campaigns[symbol].update(unit_price_fields=list(order['unit_price_fields']),last_size=float(candidate.size))
                if kind in {'buy_open', 'buy_stop'} and symbol in self.positions and stop is not None:
                    if low <= stop:
                        self._day_active_order = dict(order, kind='entry_stop')
                        exit_price = self.apply_slippage(stop, -1)
                        self._close_position(symbol, exit_price, timestamp, 'cash_day_entry_stop')
                        self._day_campaigns.pop(symbol, None)
                        record.update(protective_stop=stop, protective_exit_price=exit_price)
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
        if self._day_units is not None:
            return self._day_units.observe(timestamp, bootstrap=bootstrap)
        bars = {symbol: frame.loc[timestamp].to_dict() for symbol, frame in self._day_frames.items() if timestamp in frame.index}
        positions = {}
        equity = float(self.capital)
        for symbol, pos in self.positions.items():
            bar = self._day_bar(symbol, timestamp, required=True)
            if self.us_cash_day_successor_retirement and symbol in self._day_successor_owned:
                pending = self._pending_child_sales.get(symbol)
                if (pending is None or pending['size'] != pos.size
                        or self._day_successor_owned[symbol] != pos.size):
                    raise ValueError('Engine-owned successor must remain an intact pending sale sleeve')
                equity += pos.size * float(bar['close'])
                continue
            campaign = self._day_campaigns.get(symbol)
            if campaign is None or campaign["entry_time"] != pos.entry_time.isoformat():
                raise ValueError(f"UNKNOWN_DAY_ORDER_CAMPAIGN:{symbol}:{timestamp}")
            equity += pos.size * float(bar["close"])
            positions[symbol] = dict(size=pos.size, entry_time=pos.entry_time.isoformat(), entry_price=pos.entry_price,
                held_bars=self._bar_idx-pos.entry_bar_idx+1, campaign=deepcopy(campaign))
        state = dict(equity=equity, available_cash=float(self.available_cash(timestamp)), positions=positions,
                     bootstrap=bootstrap)
        if self.us_cash_day_successor_retirement and self._day_successor_owned:
            state['modeled_pending_child_sales'] = {symbol:dict(size=size,
                date=str(self._pending_child_sales[symbol]['date'].date()))
                for symbol,size in self._day_successor_owned.items()}
        requests = self._day_planner(deepcopy(bars), deepcopy(state), timestamp)
        if not isinstance(requests, list) or len(requests) > 2048:
            raise ValueError("Day order planner must return a bounded list")
        accepted = []
        for request in requests:
            if not isinstance(request, dict):
                raise ValueError("Day order must be a dictionary")
            order = deepcopy(request)
            kind, symbol, identifier, qty = [order.get(k) for k in ("kind", "symbol", "id", "quantity")]
            if kind not in {"buy_limit", "buy_open", "buy_stop", "sell_stop", "sell_open", "sell_close"} or symbol not in self._day_codes:
                raise ValueError("Unsupported day order kind or symbol")
            if not isinstance(identifier, str) or not 1 <= len(identifier) <= 160 or identifier in self._day_seen_ids:
                raise ValueError("Unique nonempty day order ID required")
            if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
                raise ValueError("Positive integer day order quantity required")
            if kind in {"buy_limit", "buy_stop", "sell_stop"}:
                value = order.get("price")
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
                    raise ValueError("Finite positive day trigger price required")
            if kind in {'buy_limit', 'buy_open', 'buy_stop'}:
                if symbol in positions:
                    raise ValueError("Day buy cannot increase a held campaign")
                metadata = order.setdefault("metadata", {})
                if not isinstance(metadata, dict) or len(json.dumps(metadata, allow_nan=False)) > 4096:
                    raise ValueError("Bounded finite JSON entry metadata required")
                fields = order.get('unit_price_fields', [])
                if (not isinstance(fields,list) or len(fields)>16
                        or not all(isinstance(k,str) for k in fields) or len(set(fields))!=len(fields)
                        or not all(isinstance(k,str) and k in metadata and not isinstance(metadata[k],bool)
                                   and isinstance(metadata[k],(int,float)) and math.isfinite(metadata[k])
                                   and metadata[k]>0 for k in fields)):
                    raise ValueError('Declared finite positive metadata price fields required')
                for field in ['protective_stop','protective_distance','cash_budget','risk_budget']:
                    if field in order and (kind not in {'buy_open','buy_stop'}
                            or (field=='protective_distance' and kind!='buy_stop') or isinstance(order[field],bool)
                            or not isinstance(order[field],(int,float)) or not math.isfinite(order[field]) or order[field]<=0):
                        raise ValueError('Positive finite buy_open protection/budgets required')
                if kind == 'buy_stop':
                    if 'protective_stop' in order and 'protective_distance' in order:
                        raise ValueError('buy_stop requires one protection specification')
                    if ('protective_stop' in order and order['protective_stop'] >= order['price']
                            or 'protective_distance' in order and order['protective_distance'] >= order['price']):
                        raise ValueError('buy_stop protection must remain positive below the trigger')
                    policy = order.setdefault('intraday_stop_ordering', 'reject')
                    if not isinstance(policy, str) or policy not in {'reject', 'entry_then_stop'}:
                        raise ValueError('Explicit supported buy_stop intraday ordering required')
                    if 'risk_budget' in order and not ({'protective_stop','protective_distance'} & set(order)):
                        raise ValueError('buy_stop risk budget requires protection')
                elif 'intraday_stop_ordering' in order:
                    raise ValueError('Intraday stop ordering is specific to buy_stop')
                if kind == 'buy_open' and 'risk_budget' in order and 'protective_stop' not in order:
                    raise ValueError('buy_open risk budget requires a protective stop')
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
        if self._day_units is not None:
            if timestamp != self._day_dates[-1]:
                self._observe_day_close(timestamp)
            return super().after_rebalance_bar(timestamp, data_map, codes)
        if self.us_cash_day_orders:
            for order in self._day_pending:
                if order["kind"] != "sell_close":
                    raise ValueError("Unexpected unresolved intraday day order")
                self._match_day_order(order, timestamp)
            self._day_pending = []
            if self.us_cash_day_successor_retirement:
                self._apply_close_successors(timestamp, data_map)
            if timestamp != self._day_dates[-1]:
                self._observe_day_close(timestamp)
        return super().after_rebalance_bar(timestamp, data_map, codes)

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.us_cash_day_orders:
            if self._day_unit_journal_gzip:
                with gzip.open(Path(run_dir)/'artifacts/cash_day_orders.json.gz','wt',encoding='utf-8')as stream:
                    json.dump(self._day_journal,stream,allow_nan=False,separators=(',',':'))
            else:
                (Path(run_dir) / "artifacts/cash_day_orders.json").write_text(json.dumps(self._day_journal, indent=2, allow_nan=False))
