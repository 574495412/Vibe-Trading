"""Supported native state selector;actual funded holdings determine keepers."""

import pandas as pd
from src.quantlib.weekly_rotation import weekly_rotation_weights

POLICY = "baseline"
EXPOSURE_BY_EXECUTION = {}
WEEKLY_BY_EXECUTION = {}
SOURCE_SYMBOLS = []


class SignalEngine:
    def generate(self, data_map):
        self.data = data_map
        field, mask = (
            ("score_weekly_rotation", "decision_rotation_weekly")
            if POLICY.startswith("weekly_")
            else ("score_monthly_baseline", "decision_monthly")
        )
        scores = pd.DataFrame({s: f[field].where(f[mask].eq(1)) for s, f in data_map.items()})
        ranks = scores.rank(axis=1, ascending=False, method="first")
        values = (len(data_map) + 1 - ranks) / len(data_map)
        return {s: values[s].reindex(f.index).fillna(0.0) for s, f in data_map.items()}

    def select_rebalance_targets_from_state(self, scores, state, timestamp):
        execution = timestamp.date().isoformat()
        held = {s for s, p in state["positions"].items() if p["size"] > 1e-9}
        if POLICY in {"baseline", "full_control"}:
            ordered = sorted((s for s, v in scores.items() if v > 0), key=lambda s: (-scores[s], s))
            if len(ordered) < 10:
                return {}
            incumbents = [s for s in ordered if s in held][:10]
            protected = set(incumbents[: max(0, len(incumbents) - 1)])
            additions = [s for s in ordered if s not in protected][: 10 - len(protected)]
            decision, budget = EXPOSURE_BY_EXECUTION[execution]
            if decision >= execution:
                raise ValueError("Earlier original decision required")
            return dict.fromkeys(sorted(protected.union(additions)), budget / 10.0)
        decision = WEEKLY_BY_EXECUTION[execution]
        if decision >= execution:
            raise ValueError("Prior completed weekly decision required")
        ranking, rsi, gates = {}, {}, []
        for symbol in SOURCE_SYMBOLS:
            frame = self.data[symbol]
            # Avoid the engine's per-symbol carried score after missing sessions.
            if pd.Timestamp(decision) not in frame.index:
                continue
            row = frame.loc[decision]
            ranking[symbol] = float(row.score_weekly_rotation)
            rsi[symbol] = float(row.rotation_rsi3)
            if pd.notna(row.rotation_market_allowed):
                gates.append(bool(row.rotation_market_allowed))
        if not gates or len(set(gates)) != 1:
            raise ValueError("One known common market state required")
        return weekly_rotation_weights(
            ranking,
            rsi,
            held,
            market_allowed=True if POLICY == "weekly_no_market_gate" else gates[0],
            require_entry_dip=POLICY != "weekly_no_entry_dip",
        )
