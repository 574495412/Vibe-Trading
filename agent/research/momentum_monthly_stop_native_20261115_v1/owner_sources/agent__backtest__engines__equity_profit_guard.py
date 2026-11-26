"""Opt-in close-observed profit giveback exits in native equity cash accounts.

Local adaptation of crypto profit-tail discipline, not an NFI reproduction.
No prices or fills are simulated here: reductions use the native planner,
capacity rules and commits. All observations and execution links are audited.

The default mode preserves the original half-arm-gain research rule. Explicit
``stepped20_25_40`` mode locks 7/15/25% of initial opening notional after net
campaign gains strictly exceed 20/25/40%, respectively. It is a local daily
adaptation of Freqtrade's stepped-stoploss example, not its intrabar matcher.
"""

import json
import math
from pathlib import Path

import pandas as pd

from backtest.engines.monthly_price_stop import monthly_stop_reference


class EquityProfitGuardMixin:
    def __init__(self, config):
        super().__init__(config)
        enabled = config.get("equity_profit_guard", False)
        mode = config.get("equity_profit_guard_mode", "half_arm_gain")
        if not isinstance(mode, str) or mode not in {"half_arm_gain", "stepped20_25_40", "month_reference_loss10"}:
            raise ValueError("unknown equity_profit_guard_mode")
        if not isinstance(enabled, bool):
            raise ValueError("equity_profit_guard must be boolean")
        if enabled and (
            not (config.get("us_cash_account") or config.get("hk_cash_account"))
            or self.position_adjustment != "rebalance"
            or config.get("rebalance_mask") is None
            or config.get("interval", "1D") != "1D"
        ):
            raise ValueError("profit guard requires daily cash rebalance with an explicit execution mask")
        if enabled and mode == 'month_reference_loss10' and not config.get('us_cash_account'):
            raise ValueError('Month-reference stop requires US cash/XNYS prices')
        self.equity_profit_guard = enabled
        self.equity_profit_guard_mode = mode
        self.requires_rebalance_selector = enabled
        self._profit_guard_state = {}
        self._profit_guard_blocked = {}
        self._profit_guard_journal = []

    def prepare_rebalance_scores(self, scores, timestamp):
        scores = super().prepare_rebalance_scores(scores, timestamp)
        if not self.equity_profit_guard:
            return scores
        # A fully exited name can return only at a later scheduled selection.
        for symbol, day in list(self._profit_guard_blocked.items()):
            monthly_reset = (self.equity_profit_guard_mode == 'month_reference_loss10'
                             and pd.Timestamp(day).strftime('%Y-%m') != timestamp.strftime('%Y-%m'))
            legacy_reset = (self.equity_profit_guard_mode != 'month_reference_loss10'
                            and day < timestamp and symbol not in self.positions)
            if monthly_reset or legacy_reset:
                del self._profit_guard_blocked[symbol]
        return {s: (0.0 if s in self._profit_guard_blocked else v) for s, v in scores.items()}

    def before_rebalance_bar(self, timestamp, data_map, codes):
        stopped = super().before_rebalance_bar(timestamp, data_map, codes)
        if not self.equity_profit_guard or stopped:
            return stopped
        for symbol, state in list(self._profit_guard_state.items()):
            pos = self.positions.get(symbol)
            if (self.equity_profit_guard_mode == 'month_reference_loss10'
                    and state['month'] != timestamp.strftime('%Y-%m')):
                self._profit_guard_blocked.pop(symbol, None)
                del self._profit_guard_state[symbol]
                self._profit_guard_journal.append(dict(event='cancel', date=str(timestamp.date()),
                    symbol=symbol, reason='monthly_reference_reset'))
                continue
            action = any(e["symbol"] == symbol and e["kind"] != "dividend"
                         and state["observed_date"] < e["date"] <= str(timestamp.date())
                         for e in self._cash_events)
            if self.equity_profit_guard_mode == 'month_reference_loss10':
                # A pending prior-close exit remains valid across a supported
                # split: the native owner has already transformed its quantity.
                unsupported = [e for e in self._cash_events if e['symbol'] == symbol
                    and e['kind'] not in {'dividend', 'cash_dividend', 'split'}
                    and state['observed_date'] < e['date'] <= str(timestamp.date())]
                if unsupported and pos is not None:
                    raise ValueError(f'UNKNOWN_MONTHLY_STOP_ACTION:{symbol}:{timestamp.date()}')
                action = False
            if pos is None or pos.entry_time.isoformat() != state["entry_time"] or action:
                if action:
                    self._profit_guard_blocked.pop(symbol, None)
                self._profit_guard_journal.append({"event": "cancel", "date": str(timestamp.date()),
                    "symbol": symbol, "reason": "corporate_action" if action else "campaign_changed"})
                del self._profit_guard_state[symbol]
                continue
            if not state["pending"]:
                continue
            if not pd.Timestamp(state["observed_date"]) < timestamp:
                raise RuntimeError("profit guard cannot execute on its observation bar")
            self._profit_guard_blocked[symbol] = timestamp
            if symbol in self._cash_retry_pending:
                self._cancel_cash_retry(symbol, timestamp, "profit_guard")
            frame = data_map.get(symbol)
            if frame is None or timestamp not in frame.index:
                continue
            self._active_symbol = symbol
            bar = frame.loc[timestamp]
            if not self.can_execute(symbol, 0, bar):
                continue
            raw = self.execution_open(bar)
            price = self.apply_slippage(raw, -pos.direction)
            self._validate_rebalance_values(raw, price, positive=True)
            orders, opens = self.constrain_rebalance_orders([self._plan_reduction(pos, 0.0, price)], [], timestamp)
            assert not opens
            first = len(self.fill_records)
            for order in orders:
                if order.target_size <= 1e-9:
                    self._close_position(symbol, order.price, timestamp, "profit_guard")
                else:
                    self._execute_partial_reduction(order, timestamp)
            self._profit_guard_journal.append({"event": "execute", "date": str(timestamp.date()),
                "symbol": symbol, "observation_date": state["observed_date"], "entry_time": state["entry_time"],
                "first_fill_index": first, "fill_count": len(self.fill_records) - first,
                "remaining_quantity": self.positions[symbol].size if symbol in self.positions else 0.0})
            if symbol not in self.positions:
                del self._profit_guard_state[symbol]
        return stopped

    def validate_rebalance_selection(self, selected, timestamp):
        super().validate_rebalance_selection(selected, timestamp)
        if self.equity_profit_guard and any(abs(selected.get(s, 0.0)) > 1e-9
                                          for s in self._profit_guard_blocked):
            raise ValueError("rebalance selector attempted to reopen a profit-guard blocked campaign")

    def after_rebalance_bar(self, timestamp, data_map, codes):
        stopped = super().after_rebalance_bar(timestamp, data_map, codes)
        if not self.equity_profit_guard or stopped:
            return stopped
        if self.equity_profit_guard_mode == 'month_reference_loss10':
            return self._observe_monthly_price_stop(timestamp, data_map, stopped)
        for symbol, pos in sorted(self.positions.items()):
            if pos.direction != 1 or pos.leverage != 1:
                raise ValueError("profit guard supports unlevered long campaigns only")
            frame = data_map.get(symbol)
            if frame is None or timestamp not in frame.index:
                # The owning cash-account hook already admits only evidenced
                # suspensions. An absent quote cannot create a new observation.
                continue
            close = float(frame.loc[timestamp, "close"])
            if not math.isfinite(close) or close <= 0:
                raise ValueError(f"UNKNOWN_PROFIT_GUARD_CLOSE:{symbol}:{timestamp}")
            self._active_symbol = symbol
            price = self.apply_slippage(close, -pos.direction)
            exit_fee = self.calc_commission(pos.size, price, pos.direction, is_open=False)
            realized = sum(t.pnl - t.commission for t in self.trades
                           if t.symbol == symbol and t.direction == pos.direction and t.entry_time == pos.entry_time)
            pnl = realized + self._calc_pnl(symbol, pos.direction, pos.size, pos.entry_price, price)
            pnl -= pos.entry_commission + exit_fee
            opening = [f for f in self.fill_records if f.symbol == symbol
                       and f.action == "open" and f.timestamp == pos.entry_time]
            if len(opening) != 1 or opening[0].notional <= 0 or not math.isfinite(pnl):
                raise ValueError(f"UNKNOWN_PROFIT_GUARD_CAMPAIGN:{symbol}:{timestamp}")
            initial = opening[0].notional
            key = pos.entry_time.isoformat()
            state = self._profit_guard_state.get(symbol)
            if state is None or state["entry_time"] != key:
                state = {"entry_time": key, "armed": False, "pending": False,
                         "peak": None, "allowance": None, "arm_date": None}
                self._profit_guard_state[symbol] = state
            if self.equity_profit_guard_mode == "half_arm_gain":
                if not state["armed"] and pnl >= 0.005 * initial:
                    state.update(armed=True, peak=pnl, allowance=pnl / 2, arm_date=str(timestamp.date()))
                if state["armed"]:
                    state["peak"] = max(state["peak"], pnl)
                    state["pending"] = state["pending"] or pnl <= state["peak"] - state["allowance"]
            else:
                observe_stepped_profit(state, pnl, initial, str(timestamp.date()))
            state["observed_date"] = str(timestamp.date())
            self._profit_guard_journal.append({"event": "observe", "date": str(timestamp.date()),
                "symbol": symbol, "quantity": pos.size, "entry_price": pos.entry_price,
                "remaining_entry_fee": pos.entry_commission, "close": close, "liquidation_price": price,
                "exit_fee": exit_fee, "realized_net_pnl": realized, "net_liquidation_pnl": pnl,
                "initial_notional": initial, **state})
        return stopped

    def _observe_monthly_price_stop(self, timestamp, data_map, stopped):
        for symbol, pos in sorted(self.positions.items()):
            if pos.direction != 1 or pos.leverage != 1:
                raise ValueError('Month-reference stop supports unlevered long positions only')
            frame = data_map.get(symbol)
            if frame is None or timestamp not in frame.index:
                raise ValueError(f'UNKNOWN_MONTHLY_STOP_CLOSE:{symbol}:{timestamp.date()}')
            close = float(frame.at[timestamp, 'close'])
            if not math.isfinite(close) or close <= 0:
                raise ValueError(f'UNKNOWN_MONTHLY_STOP_CLOSE:{symbol}:{timestamp.date()}')
            reference = monthly_stop_reference(symbol, frame, timestamp, self._cash_events)
            state = self._profit_guard_state.get(symbol)
            key = pos.entry_time.isoformat()
            if state is None or state['entry_time'] != key or state['month'] != reference['month']:
                state = dict(entry_time=key, pending=False, **reference)
                self._profit_guard_state[symbol] = state
            state.update(reference)
            state['pending'] = state['pending'] or close <= reference['stop_level']
            state['observed_date'] = str(timestamp.date())
            self._profit_guard_journal.append(dict(event='observe', date=str(timestamp.date()),
                symbol=symbol, quantity=pos.size, close=close, mode='month_reference_loss10', **state))
        return stopped

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.equity_profit_guard:
            (Path(run_dir) / "artifacts/profit_guard.json").write_text(
                json.dumps(self._profit_guard_journal, indent=2, allow_nan=False))


def observe_stepped_profit(state, pnl, initial, day):
    """Ratchet native campaign dollars;never loosen a floor after retracement."""
    if not math.isfinite(pnl) or not math.isfinite(initial) or initial <= 0:
        raise ValueError("Invalid stepped campaign observation")
    for threshold, fraction in ((.20, .07), (.25, .15), (.40, .25)):
        if pnl > threshold * initial:
            if not state["armed"]:
                state.update(armed=True, peak=pnl, arm_date=day)
            state["locked_pnl"] = max(state.get("locked_pnl", 0.0), fraction * initial)
    if state["armed"]:
        state["peak"] = max(state["peak"], pnl)
        state["pending"] = state["pending"] or pnl <= state["locked_pnl"]
