"""Rebuild target selections from observed pretrade holdings; no hypothetical fills."""

from collections import defaultdict
import json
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
    guard = json.loads((run / "artifacts/profit_guard.json").read_text()) if cfg["equity_profit_guard"] else []
    executions = defaultdict(list)
    observations = defaultdict(list)
    for event in guard:
        if event["event"] == "execute":
            executions[event["date"]].append(event)
        if event["event"] == "observe":
            observations[event["date"]].append(event)
    allfills = [f for day in fills.values() for f in day]
    risk_indices = {i for day in executions.values() for e in day
                    for i in range(e["first_fill_index"], e["first_fill_index"] + e["fill_count"])}
    risk_fills = {id(allfills[i]) for i in risk_indices}
    blocked, previous_observations = {}, {}
    held = defaultdict(float)
    expected = pd.DataFrame(0.0, index=targets.index, columns=targets.columns)
    decisions = []
    last = {}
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
        for a in actions[day]:
            if a["kind"] != "dividend" and a["symbol"] in previous_observations:
                previous_observations.pop(a["symbol"])
                blocked.pop(a["symbol"], None)
        for symbol, observation in previous_observations.items():
            if observation["pending"] and held[symbol] > 1e-9:
                blocked[symbol] = day
        for f in fills[day]:
            if f["reason"] == "modeled_delivered_share_sale" or id(f) in risk_fills:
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
                for symbol, exitday in list(blocked.items()):
                    if exitday < day and held[symbol] < 1e-9:
                        del blocked[symbol]
                scores = {s: v for s, v in scores.items() if s not in blocked}
                if row["market"] == "US":
                    scores = {s:v for s,v in scores.items() if held[s]>1e-9 or
                        (np.isfinite(data[s].iloc[data[s].index.get_loc(ts)-1].entry_adx14) and
                         data[s].iloc[data[s].index.get_loc(ts)-1].entry_adx14>=25)}
                ranked = sorted(scores, key=lambda s: (-scores[s], s))
                n = 10 if row["market"] == "US" else 3
                incumbent = sorted(
                    (s for s, q in held.items() if q > 1e-9 and s in scores), key=lambda s: (-scores[s], s)
                )[:n]
                selected = set(incumbent)
                if len(ranked) < n:
                    selected = set(ranked) if row["market"] == "US" else set()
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
                if row["market"] == "HK" and row["policy"] == "original":
                    selected = set(ranked[:n])
                budget = 1.0 if row["market"] == "US" else 0.8
                if row["policy"] in {"off", "on", "equal", "original"}:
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
            if f["reason"] != "modeled_delivered_share_sale" and id(f) not in risk_fills:
                held[f["symbol"]] += f["signed_quantity"]
        for event in observations[day]:
            previous_observations[event["symbol"]] = event
    error = float((targets - expected).abs().to_numpy().max())
    assert error < 1e-12, (row["key"], error)
    (run / "verified_target_selections.json").write_text(json.dumps(decisions, indent=2) + "\n")
    return error
