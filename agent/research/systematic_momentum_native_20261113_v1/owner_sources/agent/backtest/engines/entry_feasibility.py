"""Opt-in native HK entry feasibility before filling ranked selection slots.

This is a local execution policy, not a factor or a price prediction. Orders
remain subject to native fees, whole board lots, available cash and capacity.
"""

import json
import math
from pathlib import Path


class EntryFeasibilityMixin:
    def __init__(self, config):
        super().__init__(config)
        enabled = config.get("entry_feasibility", False)
        weight = config.get("entry_feasibility_slot_weight")
        scope = config.get("entry_feasibility_symbols")
        if not isinstance(enabled, bool):
            raise ValueError("entry_feasibility must be boolean")
        if weight is not None and (isinstance(weight, bool) or not isinstance(weight, (float, int))
                or not math.isfinite(weight) or not 0 < weight <= 1):
            raise ValueError("entry_feasibility_slot_weight must be in (0,1]")
        if enabled and (not config.get("hk_cash_account") or config.get("us_cash_account")
                or not config.get("hk_require_explicit_lots") or weight is None
                or config.get("interval", "1D") != "1D" or self.position_adjustment != "rebalance"):
            raise ValueError("entry_feasibility requires daily HK cash/explicit lots/fixed slot weight/rebalance")
        if scope is not None:
            if (not enabled or not isinstance(scope, list) or not scope
                    or any(not isinstance(s, str) or len(s) != 7
                           or not s[:4].isdigit() or not s.endswith(".HK") for s in scope)
                    or len(set(scope)) != len(scope)):
                raise ValueError("entry_feasibility_symbols requires enabled policy and unique canonical HK symbols")
        self.entry_feasibility = enabled
        self.entry_feasibility_slot_weight = weight
        self.entry_feasibility_symbols = frozenset(scope) if scope is not None else None
        self.requires_rebalance_selector = getattr(self, "requires_rebalance_selector", False) or enabled
        self._entry_context = None
        self._entry_blocked = set()
        self._entry_feasibility_journal = []

    def prepare_target_rebalance_session(self, timestamp, data_map, codes, equity, *, scheduled, stopped, terminal):
        super().prepare_target_rebalance_session(timestamp, data_map, codes, equity,
            scheduled=scheduled, stopped=stopped, terminal=terminal)
        if self.entry_feasibility:
            if self.entry_feasibility_symbols is not None and not self.entry_feasibility_symbols <= data_map.keys():
                raise ValueError("entry_feasibility_symbols contains symbols missing from native data")
            self._entry_context = (timestamp, data_map, equity) if scheduled and not stopped else None
            self._entry_blocked.clear()

    def prepare_rebalance_scores(self, scores, timestamp):
        scores = super().prepare_rebalance_scores(scores, timestamp)
        if not self.entry_feasibility:
            return scores
        if self._entry_context is None or self._entry_context[0] != timestamp:
            raise ValueError("Missing current native entry feasibility context")
        _, data_map, equity = self._entry_context
        result = dict(scores)
        active = self._active_symbol
        try:
            for symbol, score in sorted(scores.items()):
                if self.entry_feasibility_symbols is not None and symbol not in self.entry_feasibility_symbols:
                    continue
                if not math.isfinite(score) or score <= 0:
                    continue
                held = symbol in self.positions and self.positions[symbol].size > 1e-9
                order = None if held else self._plan_open_order(symbol, self.entry_feasibility_slot_weight,
                    data_map.get(symbol), timestamp, equity, observe=False, require_positive_price=True)
                allowed = held or order is not None
                if not allowed:
                    result[symbol] = 0.0
                    self._entry_blocked.add(symbol)
                self._entry_feasibility_journal.append({"date": str(timestamp.date()), "symbol": symbol,
                    "lagged_score": score, "held_exempt": held, "allowed": allowed,
                    "open_equity": equity, "slot_weight": self.entry_feasibility_slot_weight,
                    "native_planned_quantity": order.size if order else None,
                    "native_execution_price": order.price if order else None,
                    "native_planned_fee": order.commission if order else None})
        finally:
            self._active_symbol = active
        return result

    def validate_rebalance_selection(self, selected, timestamp):
        super().validate_rebalance_selection(selected, timestamp)
        if self.entry_feasibility:
            for symbol, weight in selected.items():
                if self.entry_feasibility_symbols is not None and symbol not in self.entry_feasibility_symbols:
                    continue
                if weight != 0 and (symbol in self._entry_blocked or
                        abs(weight - self.entry_feasibility_slot_weight) > 1e-10):
                    raise ValueError("Entry selection violates native feasibility/fixed slot weight")

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.entry_feasibility:
            (Path(run_dir) / "artifacts/entry_feasibility.json").write_text(
                json.dumps(self._entry_feasibility_journal, indent=2, allow_nan=False))
