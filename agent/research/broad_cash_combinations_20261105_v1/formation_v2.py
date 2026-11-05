"""Exact-rational score repair before any new economic evaluation.

Preserve v1 intents and their source. Only enforce the already registered
mathematical tie rule; no formulas, directions, universes or weights change.
"""
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from collections import defaultdict
from .register import HERE, INPUTS, read, save, sha
from .formation import selection


def rank_exact(values):
    converted = {key: Decimal(str(value)) for key, value in values.items()}
    if any(not x.is_finite() for x in converted.values()):
        raise ValueError('Nonfinite accounting input')
    ordered = sorted(converted, key=lambda key: (converted[key], key))
    result = {}
    start = 0
    while start < len(ordered):
        stop = start + 1
        while stop < len(ordered) and converted[ordered[stop]] == converted[ordered[start]]:
            stop += 1
        rank = Fraction(start + 1 + stop, 2 * (len(ordered) + 1))
        for key in ordered[start:stop]:
            result[key] = rank
        start = stop
    return result


def blend_exact(ranks, components):
    factors = list(components)
    if not factors or sum((Fraction(w) for w in components.values()), Fraction(0)) != 1:
        raise ValueError('Components must sum exactly to one')
    common = set(ranks[factors[0]])
    if any(set(ranks[k]) != common for k in factors):
        raise ValueError('Every component must use the same eligible issuer mask')
    return {cik: sum((Fraction(w) * ranks[k][cik] for k, w in components.items()), Fraction(0)) for cik in common}


def run():
    protocol = read(HERE / 'protocol.json')
    original = read(HERE / 'formation/decisions.json')
    original_seal = read(HERE / 'formation/seal.json')
    if sha(HERE / 'formation/decisions.json') != original_seal['decisions_sha256'] or sha(HERE / 'formation.py') != original_seal['code_sha256']:
        raise ValueError('Original formation changed')
    for path, expected in protocol['sources'].items():
        if sha(path) != expected:
            raise ValueError('Frozen source changed')
    folder = HERE / 'formation_v2'
    folder.mkdir(exist_ok=False)
    save(folder / 'implementation.json', {
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(), 'code_sha256': sha(__file__),
        'selection_helper_sha256': sha(HERE / 'formation.py'),
        'protocol_sha256': sha(HERE / 'protocol.json'),
        'v1_decisions_sha256': sha(HERE / 'formation/decisions.json'),
        'repair': 'Decimal rounding could distinguish mathematically equal cross-industry blended scores; enforce rational arithmetic and registered CIK tie break.',
        'economic_returns_seen': False, 'registered_hypotheses_or_parameters_changed': False,
    })
    features = read(INPUTS / 'features.json')
    factors = protocol['normalization']['common_mask']
    members, sectors = protocol['issuer_members'], protocol['issuer_sectors']
    symbols = sorted([s for c in members.values() for s in c] + protocol['unlinked_labels_retained']) + ['SPY', 'QQQ']
    differences, repaired = [], {}
    for day, record in original.items():
        ranks = {k: {} for k in factors}
        groups = defaultdict(list)
        for cik in record['common_rank_eligible_issuers']:
            groups[sectors[cik]].append(cik)
        for group in groups.values():
            for factor in factors:
                ranks[factor].update(rank_exact({c: features[day][c]['values'][factor] for c in group}))
        q_ranks = {}
        q_groups = defaultdict(list)
        for cik in record['Q_own_mask_eligible_issuers']:
            q_groups[sectors[cik]].append(cik)
        for group in q_groups.values():
            q_ranks.update(rank_exact({c: features[day][c]['values']['Q'] for c in group}))
        new_allocations = dict(record['allocations'])
        for name, candidate in protocol['candidates'].items():
            scores = blend_exact(ranks, candidate['components'])
            new_allocations[name] = selection(scores, members, symbols)
            new_allocations[name]['scores'] = {c: str(v) for c, v in scores.items()}
        for factor in factors:
            new_allocations[factor + '_only_common'] = selection(ranks[factor], members, symbols)
        new_allocations['Q_only_all_known'] = selection(q_ranks, members, symbols)
        for name, allocation in new_allocations.items():
            old = record['allocations'][name]
            added = sorted(set(allocation['selected_issuers']) - set(old['selected_issuers']))
            removed = sorted(set(old['selected_issuers']) - set(allocation['selected_issuers']))
            changed_weights = [s for s in symbols if Decimal(allocation['weights'][s]) != Decimal(old['weights'][s])]
            if allocation['ranking'] != old['ranking'] or changed_weights:
                differences.append({'date': day, 'strategy': name, 'added_issuers': added,
                    'removed_issuers': removed, 'changed_weight_symbols': changed_weights,
                    'ranking_order_changed': allocation['ranking'] != old['ranking']})
        repaired[day] = {**record, 'allocations': new_allocations,
            'common_percentiles': {k: {c: str(v) for c, v in ranks[k].items()} for k in factors},
            'Q_own_mask_percentiles': {c: str(v) for c, v in q_ranks.items()},
            'score_arithmetic': 'EXACT_RATIONAL', 'v1_preserved': True}
    save(folder / 'decisions.json', repaired)
    save(folder / 'repair_review.json', {'status': 'PRE_RETURN_ARITHMETIC_REPAIR_ONLY',
        'date_strategy_rankings_changed': len(differences),
        'date_strategy_weight_vectors_changed': sum(bool(d['changed_weight_symbols']) for d in differences),
        'differences': differences, 'no_new_economic_returns_computed': True,
        'protocol_sha256_unchanged': sha(HERE / 'protocol.json'), 'orders_enabled': False})
    save(folder / 'seal.json', {'sealed_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'code_sha256': sha(__file__),
        'helper_code_sha256': sha(HERE / 'formation.py'), 'decisions_sha256': sha(folder / 'decisions.json'),
        'original_formation_seal_sha256': sha(HERE / 'formation/seal.json'),
        'prices_or_returns_loaded': False, 'orders_enabled': False})
    print({'decisions': len(repaired), 'changed_rankings': len(differences),
        'changed_target_vectors': sum(bool(d['changed_weight_symbols']) for d in differences),
        'strategy_parameters_changed': False})


if __name__ == '__main__':
    run()
