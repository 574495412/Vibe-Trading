"""Independent desired-target audit from actual fills, actions and source ranks."""
from collections import defaultdict
from fractions import Fraction
from decimal import Decimal, localcontext
import json
import pandas as pd


def expected_panel(row, prepared, protocol, data, targets, artifacts):
    rules = protocol['markets'][row['market']]
    calendar = prepared['calendars'][str(row['horizon'])]
    decisions = dict(zip(calendar['executions'], calendar['decisions'], strict=True))
    risk = pd.read_csv(prepared['risk_path'],index_col=0,dtype=str) if row['policy']=='inverse_risk' else None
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
            score_policy='baseline' if risk is not None else row['policy']
            field = f"score_{row['horizon']}_{score_policy}"
            values = {s: f.loc[decision, field] for s, f in data.items() if pd.Timestamp(decision) in f.index}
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
            swaps = len(set(incumbents) - selected)
            assert swaps <= protocol['replacement_limit']
            expected.loc[date] = 0.
            if selected and risk is None:
                expected.loc[date, sorted(selected)] = rules['budget'] / rules['top_k']
            if selected and risk is not None:
                with localcontext() as ctx:
                    ctx.prec=35
                    inv={symbol:1/-Decimal(risk.at[decision,symbol]) for symbol in selected}
                    denominator=sum(inv.values())
                    for symbol,weight in inv.items():
                        expected.at[date,symbol]=float(
                            Decimal(str(rules['budget']))*(Decimal('0.5')/rules['top_k']+Decimal('0.5')*weight/denominator))
            records.append({'decision': decision, 'execution': day, 'held_before': sorted(actual),
                            'selected': sorted(selected), 'elective_replacements': swaps,
                            'forced_ineligible': sorted(actual - rank.keys())})
        for fill in fills[day]:
            if fill['reason'] != 'modeled_delivered_share_sale':
                held[fill['symbol']] += fill['signed_quantity']
    assert len(records) == len(calendar['decisions'])
    return expected.ffill().fillna(0.), records
