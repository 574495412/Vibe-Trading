"""Independent desired targets from recorded actual fills and raw feature rows."""

from collections import defaultdict
from fractions import Fraction
import json
import math
import pandas as pd
from baseline_target_audit import expected_panel as baseline_expected


def expected_panel(row, prepared, protocol, data, targets, artifacts):
    if row["horizon"] == "monthly":
        return baseline_expected(row, prepared, protocol, data, targets, artifacts)
    from common import HERE

    members = list(pd.read_csv(HERE / "runtime/inputs_recent/source_scores.csv", nrows=0).columns[1:])
    calendar = prepared["calendars"]["weekly"]
    decisions = dict(zip(calendar["executions"], calendar["decisions"], strict=True))
    fills, actions = defaultdict(list), defaultdict(list)
    for line in (artifacts / "fills.jsonl").read_text().splitlines():
        fill = json.loads(line)
        fills[fill["timestamp"][:10]].append(fill)
    for action in json.loads((artifacts / "corporate_action_journal.json").read_text()):
        actions[action["processed_session"]].append(action)
    held = defaultdict(float)
    expected = pd.DataFrame(float("nan"), index=targets.index, columns=targets.columns)
    records = []
    for date in targets.index:
        day = date.date().isoformat()
        for action in actions[day]:
            symbol, qty = action["symbol"], held[action["symbol"]]
            assert abs(qty - action["held_size"]) < 1e-7
            if action["kind"] == "split":
                held[symbol] = qty * action["ratio"] - action.get("fractional_size", 0)
            elif action["kind"] == "merger":
                held[symbol] = 0
            if action.get("child"):
                q = Fraction(int(qty) * action["stock_ratio_numerator"], action["stock_ratio_denominator"])
                held[action["child"]] += q.numerator // q.denominator
        for fill in fills[day]:
            if fill["reason"] == "modeled_delivered_share_sale":
                held[fill["symbol"]] += fill["signed_quantity"]
        if day in decisions:
            decision = decisions[day]
            values, rsi, gates = {}, {}, []
            for symbol in members:
                if pd.Timestamp(decision) not in data[symbol].index:
                    continue
                f = data[symbol].loc[decision]
                values[symbol] = float(f.score_weekly_rotation)
                rsi[symbol] = float(f.rotation_rsi3)
                if pd.notna(f.rotation_market_allowed):
                    gates.append(bool(f.rotation_market_allowed))
            assert gates and len(set(gates)) == 1
            top = sorted((s for s in values if math.isfinite(values[s])), key=lambda s: (-values[s], s))[:10]
            current = {s for s, qty in held.items() if qty > 1e-9}
            allowed = row["policy"] == "weekly_no_market_gate" or gates[0]
            selected = []
            if allowed:
                for symbol in top:
                    if (
                        symbol in current
                        or row["policy"] == "weekly_no_entry_dip"
                        or (math.isfinite(rsi[symbol]) and rsi[symbol] < 50.0)
                    ):
                        selected.append(symbol)
            expected.loc[date] = 0.0
            expected.loc[date, selected] = 0.1
            records.append(
                dict(
                    decision=decision,
                    execution=day,
                    selected=selected,
                    top10=top,
                    held_before=sorted(current),
                    elective_replacements=None,
                    gross_target=0.1 * len(selected),
                    market_allowed=bool(allowed),
                    held_top10_retained=sorted(current & set(top) & set(selected)),
                    source_calendar_and_weights_verified=True,
                )
            )
        for fill in fills[day]:
            if fill["reason"] != "modeled_delivered_share_sale":
                held[fill["symbol"]] += fill["signed_quantity"]
    assert len(records) == len(decisions)
    return expected.ffill().fillna(0.0), records
