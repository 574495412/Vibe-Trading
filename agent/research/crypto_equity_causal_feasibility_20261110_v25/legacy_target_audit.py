"""Rebuild target selections from observed pretrade holdings; no hypothetical fills."""

from collections import defaultdict
import json
import math
import numpy as np
import pandas as pd


def audit_targets(row, run, cfg, data, targets):
    fills = defaultdict(list)
    actions = defaultdict(list)
    for line in (run / "artifacts/fills.jsonl").read_text().splitlines():
        fill = json.loads(line)
        fills[fill["timestamp"][:10]].append(fill)
    for action in json.loads((run / "artifacts/corporate_action_journal.json").read_text()):
        actions[action["processed_session"]].append(action)
    held = defaultdict(float)
    expected = pd.DataFrame(0.0, index=targets.index, columns=targets.columns)
    decisions = []
    last = {}
    entry_checks = defaultdict(list)
    if row["policy"] in {"feasible", "combined"}:
        for check in json.loads((run / "artifacts/entry_feasibility.json").read_text()):
            entry_checks[check["date"]].append(check)
    for ts in targets.index:
        day = str(ts.date())
        for a in actions[day]:
            symbol = a["symbol"]
            q = held[symbol]
            assert abs(q - a["held_size"]) < 1e-6
            if a["kind"] == "split":
                held[symbol] = q * a["ratio"] - a.get("fractional_size", 0)
            elif a["kind"] == "merger":
                held[symbol] = 0
            if a.get("child"):
                held[a["child"]] += q * a["ratio"]
        for f in fills[day]:
            if f["reason"] == "modeled_delivered_share_sale":
                held[f["symbol"]] += f["signed_quantity"]
        if day in cfg["rebalance_mask"]:
            if row["policy"] in ["benchmark", "aggressive"]:
                last = {s: 1.0 for s in data}
            else:
                scores = {}
                for symbol, f in data.items():
                    i = f.index.get_loc(ts)
                    assert i > 0
                    v = f.iloc[i - 1]
                    if row["market"] == "US":
                        if v.eligible == 1 and np.isfinite(v.score_MOM) and np.isfinite(v.score_HIGH):
                            scores[symbol] = v.score_MOM
                    elif v.core_member == 1 and v.active == 1 and np.isfinite(v.riskadj_score):
                        scores[symbol] = v.riskadj_score
                if row["policy"] in {"feasible", "combined"}:
                    checks = {c["symbol"]: c for c in entry_checks[day]}
                    assert set(checks) == set(scores)
                    allowed = set()
                    for symbol, check in checks.items():
                        assert check["held_exempt"] == (held[symbol] > 1e-9)
                        if held[symbol] > 1e-9:
                            assert check["allowed"] and check["native_planned_quantity"] is None
                            allowed.add(symbol)
                            continue
                        price = data[symbol].loc[ts, "open"] * (1 + cfg["slippage_hk"])
                        lot = cfg["hk_lot_sizes"][symbol]
                        qty = math.floor(check["open_equity"] * (.8/3) / price / lot) * lot
                        assert check["slot_weight"] == .8/3 and check["allowed"] == (qty > 0)
                        if qty > 0:
                            assert check["native_planned_quantity"] == qty
                            assert abs(check["native_execution_price"] - price) < 1e-9
                            assert abs(check["native_planned_fee"] - max(cfg["hk_minimum_fee"], qty * price * cfg["hk_all_in_fee_bps"] / 10000)) < 1e-7
                            allowed.add(symbol)
                    scores = {s: value for s, value in scores.items() if s in allowed}
                ranked = sorted(scores, key=lambda s: (-scores[s], s))
                n = 10 if row["market"] == "US" else 3
                incumbent = sorted(
                    (s for s, q in held.items() if q > 1e-9 and s in scores), key=lambda s: (-scores[s], s)
                )[:n]
                selected = set(incumbent)
                if len(ranked) < n:
                    selected = set(ranked) if row["policy"] != "off" else set()
                else:
                    for symbol in ranked:
                        if symbol in selected:
                            continue
                        if len(selected) < n:
                            selected.add(symbol)
                            continue
                        worst = max(selected, key=lambda s: (-scores[s], s))
                        # The worst has the largest rank index, independent of ties.
                        rank = {s: i for i, s in enumerate(ranked)}
                        worst = max(selected, key=rank.__getitem__)
                        if rank[symbol] >= rank[worst] or len(set(incumbent) - selected) >= 1:
                            break
                        selected.remove(worst)
                        selected.add(symbol)
                if row["policy"] in {"buffer", "combined"}:
                    selected = set(incumbent)
                    incoming = [s for s in ranked[:n] if s not in selected]
                    free = n - len(selected)
                    selected.update(incoming[:free])
                    rank = {s:i+1 for i,s in enumerate(ranked)}
                    outside = [s for s in incumbent if rank[s] > 2*n]
                    if len(selected) == n and len(incoming) > free and outside:
                        selected.remove(max(outside,key=rank.__getitem__))
                        selected.add(incoming[free])
                    assert set(s for s in incumbent if rank[s] <= 2*n) <= selected
                    assert all(rank[s] <= n for s in selected-set(incumbent))
                if row["market"] == "HK" and row["policy"] == "original":
                    selected = set(ranked[:n])
                budget = 1.0 if row["market"] == "US" else 0.8
                if row["policy"] in {"off", "buffer", "feasible", "combined", "equal", "original"}:
                    last = dict.fromkeys(selected, budget / n)
                else:
                    # Independent capped proportional calculation by scalar bisection.
                    rank = {s: i + 1 for i, s in enumerate(ranked)}
                    strength = {s: (len(data) + 1 - rank[s]) / len(data) for s in selected}
                    cap = 2 * budget / n
                    lo, hi = 0.0, budget / min(strength.values())
                    for _ in range(80):
                        scale = (lo + hi) / 2
                        total = sum(min(cap, scale * v) for v in strength.values())
                        if total < budget:
                            lo = scale
                        else:
                            hi = scale
                    last = {s: min(cap, (lo + hi) / 2 * v) for s, v in strength.items()}
                if row["policy"] in {"feasible", "combined"}:
                    for symbol in selected:
                        if held[symbol] <= 1e-9:
                            i = data[symbol].index.get_loc(ts)
                            assert i > 0 and symbol in allowed
                elective = len(set(incumbent) - selected)
                assert elective <= 1 or (row["market"] == "HK" and row["policy"] == "original")
                decisions.append(
                    {
                        "date": day,
                        "elective_replacements": elective,
                        "selected": sorted(selected),
                        "funded_incumbents": incumbent,
                    }
                )
            expected.loc[ts] = [last.get(s, 0.0) for s in expected]
        else:
            expected.loc[ts] = [last.get(s, 0.0) for s in expected]
        for f in fills[day]:
            if f["reason"] != "modeled_delivered_share_sale":
                held[f["symbol"]] += f["signed_quantity"]
    error = float((targets - expected).abs().to_numpy().max())
    assert error < 1e-12, (row["key"], error)
    (run / "verified_target_selections.json").write_text(json.dumps(decisions, indent=2) + "\n")
    return error
