"""Independent desired-target audit from actual fills, actions and source ranks."""
from collections import defaultdict
from fractions import Fraction
import json
from itertools import combinations

import numpy as np
import pandas as pd


def expected_panel(row, prepared, protocol, data, targets, artifacts):
    rules = protocol['markets'][row['market']]
    calendar = prepared['calendars'][str(row['horizon'])]
    decisions = dict(zip(calendar['executions'], calendar['decisions'], strict=True))
    table = pd.read_csv(prepared['scores'][row['policy']]['path'],index_col=0,float_precision='round_trip')
    assert list(table.index)==calendar['decisions']
    constrained = row["policy"] == "correlation_cap"
    if constrained:
        with np.load(prepared["pair_matrix"]["path"], allow_pickle=False) as cache:
            index = {symbol:i for i,symbol in enumerate(cache["symbols"])}
            conflicts = dict(zip(cache["executions"], cache["blocked"], strict=True))
    fills, actions = defaultdict(list), defaultdict(list)
    for line in (artifacts / 'fills.jsonl').read_text().splitlines():
        f = json.loads(line)
        fills[f['timestamp'][:10]].append(f)
    for action in json.loads((artifacts / 'corporate_action_journal.json').read_text()):
        actions[action['processed_session']].append(action)
    held = defaultdict(float)
    expected = pd.DataFrame(float('nan'), index=targets.index, columns=targets.columns)
    records = []
    for date in targets.index:
        day = str(date.date())
        for a in actions[day]:
            symbol, qty = a['symbol'], held[a['symbol']]
            assert abs(qty - a['held_size']) < 1e-7
            if a['kind'] == 'split':
                held[symbol] = qty * a['ratio'] - a.get('fractional_size', 0)
            elif a['kind'] == 'merger':
                held[symbol] = 0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    delivery=Fraction(int(qty)*a['stock_ratio_numerator'],a['stock_ratio_denominator'])
                    held[a['child']] += delivery.numerator//delivery.denominator
                else:
                    held[a['child']] += qty * a['ratio']
        for fill in fills[day]:
            if fill['reason'] == 'modeled_delivered_share_sale':
                held[fill['symbol']] += fill['signed_quantity']
        if day in decisions:
            decision = decisions[day]
            values={symbol:table.at[decision,symbol] for symbol,quotes in data.items()
                    if symbol in table and pd.Timestamp(decision) in quotes.index}
            ordered = sorted((s for s in values if pd.notna(values[s])), key=lambda s: (-values[s], s))
            rank = {s: i for i, s in enumerate(ordered)}
            actual = {s for s, qty in held.items() if qty > 1e-8}
            incumbents = sorted(actual & rank.keys(), key=rank.__getitem__)[:rules['top_k']]
            selected = set(incumbents)
            if len(ordered) < rules['top_k']:
                selected.clear()
            else:
                # Fill genuine vacancies first, then allow a bounded number of
                # strictly improving swaps. This does not import the selector.
                for entrant in ordered:
                    if len(selected) >= rules['top_k']:
                        break
                    selected.add(entrant)
                for entrant in ordered:
                    if entrant in selected:
                        continue
                    worst = max(selected, key=rank.__getitem__)
                    if rank[entrant] >= rank[worst] or len(set(incumbents) - selected) >= protocol['replacement_limit']:
                        break
                    selected.remove(worst)
                    selected.add(entrant)
            risk_forced = set()
            if constrained:
                matrix = conflicts[day]
                compatible = []
                for symbol in ordered:
                    if len(compatible) == rules["top_k"]:
                        break
                    if symbol in actual and all(not matrix[index[other],index[symbol]] for other in compatible):
                        compatible.append(symbol)
                risk_forced = (actual & rank.keys()) - set(compatible)
                incumbents = compatible
                capacity = rules["top_k"]
                kept = compatible[:max(0,len(compatible)-protocol["replacement_limit"])]
                if len(ordered) < capacity:
                    kept = []
                else:
                    for symbol in ordered:
                        if len(kept) >= capacity:
                            break
                        if symbol not in kept and all(not matrix[index[other],index[symbol]] for other in kept):
                            kept.append(symbol)
                selected = set(kept)
                assert not any(matrix[index[a],index[b]] for a,b in combinations(selected,2))
            swaps = len(set(incumbents) - selected)
            assert swaps <= protocol['replacement_limit']
            expected.loc[date] = 0.
            if selected:
                expected.loc[date,sorted(selected)]=rules['budget']/rules['top_k']
            records.append({'decision': decision, 'execution': day, 'held_before': sorted(actual),
                            'selected': sorted(selected), 'elective_replacements': swaps,
                            'forced_ineligible': sorted(actual - rank.keys()),
                            'forced_correlation':sorted(risk_forced), 'target_slots':len(selected)})
        for fill in fills[day]:
            if fill['reason'] != 'modeled_delivered_share_sale':
                held[fill['symbol']] += fill['signed_quantity']
    assert len(records) == len(calendar['decisions'])
    return expected.ffill().fillna(0.), records
