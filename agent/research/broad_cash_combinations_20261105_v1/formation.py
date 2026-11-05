"""Causal accounting-rank target intents; no prices, fills or returns are loaded."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path
from zoneinfo import ZoneInfo
import exchange_calendars as xcals
import pandas as pd
from .register import HERE, INPUTS, read, save, sha

D = Decimal
ZERO = D(0)


def percentile(values):
    """Average ascending tied ranks divided by(n+1); negative values stay known."""
    if not values:
        return {}
    converted = {key: D(str(value)) for key, value in values.items()}
    if any(not value.is_finite() for value in converted.values()):
        raise ValueError('Ranks require finite known values')
    ordered = sorted(converted, key=lambda key: (converted[key], key))
    ranks = {}
    start = 0
    while start < len(ordered):
        stop = start + 1
        while stop < len(ordered) and converted[ordered[stop]] == converted[ordered[start]]:
            stop += 1
        value = D(start + 1 + stop) / D(2) / D(len(ordered) + 1)
        for key in ordered[start:stop]:
            ranks[key] = value
        start = stop
    return ranks


def known_terminal(event, asof):
    if not event or not event.get('old_common_terminates'):
        return False
    available = event['source'].get('research_available_at_with_one_hour_lag')
    if available is None:
        return False
    clock = datetime.fromisoformat(available)
    if clock.tzinfo is None or asof.tzinfo is None:
        raise ValueError('Aware source and decision clocks required')
    return event['effective_date'] <= asof.astimezone(ZoneInfo('America/New_York')).date().isoformat() and clock <= asof


def industry_ranks(values, sectors, factors, minimum=10):
    """Recompute every factor on the same within-industry eligible reference."""
    groups = defaultdict(list)
    for cik in values:
        if all(values[cik].get(k) is not None for k in factors):
            groups[sectors[cik]].append(cik)
    included, excluded, ranks = set(), {}, {k: {} for k in factors}
    for sector, members in groups.items():
        if len(members) < minimum:
            for cik in members:
                excluded[cik] = 'industry_reference_below_' + str(minimum)
            continue
        included.update(members)
        for factor in factors:
            ranks[factor].update(percentile({cik: values[cik][factor] for cik in members}))
    return ranks, included, excluded, {s: len(m) for s, m in groups.items()}


def selection(scores, issuer_members, symbols, *, top=50, slot=D('0.02')):
    ordered = sorted(scores, key=lambda cik: (-scores[cik], cik))
    chosen = ordered[:top]
    weights = dict.fromkeys(symbols, ZERO)
    for cik in chosen:
        classes = sorted(issuer_members[cik])
        each = slot / D(len(classes))
        for symbol in classes:
            weights[symbol] = each
    return {'selected_issuers': chosen, 'ranking': ordered,
        'weights': {s: str(w) for s, w in weights.items()}, 'target_gross': str(sum(weights.values()))}


def form():
    protocol = read(HERE / 'protocol.json')
    implementation = {'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'test_code_sha256': sha(HERE / 'test_formation.py'),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'prices_or_returns_loaded': False}
    save(HERE / 'formation_implementation.json', implementation)
    for path, expected in protocol['sources'].items():
        if sha(path) != expected:
            raise ValueError('Registered input changed: ' + path)
    members = protocol['issuer_members']
    sectors = protocol['issuer_sectors']
    symbols = sorted([s for group in members.values() for s in group] + protocol['unlinked_labels_retained'])
    if len(symbols) != 503 or len(set(symbols)) != 503:
        raise ValueError('Historical securities changed')
    all_symbols = symbols + ['SPY', 'QQQ']
    features = read(INPUTS / 'features.json')
    date_source = read(HERE.parent / 'financial_factor_expansion_20261105_v1/formation/decisions.json')
    events = {e['symbol']: e for e in read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events']}
    calendar = xcals.get_calendar('XNYS', start='2022-12-01', end='2026-10-02').schedule
    folder = HERE / 'formation'
    folder.mkdir(exist_ok=False)
    output = {}
    required = protocol['normalization']['common_mask']
    minimum = protocol['normalization']['minimum_reference_issuers_per_sector']
    for day, daily in sorted(features.items()):
        asof = datetime.fromisoformat(date_source[day]['asof'])
        session = pd.Timestamp(day)
        next_session = calendar.index[calendar.index.get_loc(session) + 1]
        if not pd.Timestamp(asof) > calendar.loc[session, 'close'] or pd.Timestamp(asof) >= calendar.loc[next_session, 'open']:
            raise ValueError('Decision is not strictly between completed session and next open')
        statuses = {}
        active = {}
        for cik, classes in sorted(members.items()):
            current = daily[cik]
            terminated = [s for s in classes if known_terminal(events.get(s), asof)]
            if terminated and len(terminated) != len(classes):
                raise ValueError('Partial share-class termination needs explicit class-level source review: ' + cik)
            reason = None
            if terminated:
                reason = 'successor_financial_context_not_linked' if any(events[s]['kind'] == 'HOLDING_COMPANY_SUCCESSION' for s in terminated) else 'old_common_terminated_known_by_asof'
            missing = [k for k in required if current['values'].get(k) is None]
            statuses[cik] = {'historical_symbols': sorted(classes), 'sector': sectors[cik],
                'accession': current['accession'], 'raw_values': {k: current['values'].get(k) for k in required},
                'source_state': current['source_state'], 'lifecycle_exclusion': reason,
                'missing_common_factors': missing, 'common_rank_eligible': False,
                'Q_own_mask_eligible': False, 'tradeability_and_full_lifecycle_verified': False}
            if reason is None:
                active[cik] = current['values']
        for symbol in protocol['unlinked_labels_retained']:
            statuses['UNLINKED:' + symbol] = {'historical_symbols': [symbol], 'sector': None,
                'accession': None, 'raw_values': dict.fromkeys(required), 'source_state': 'UNLINKED_ISSUER',
                'lifecycle_exclusion': None, 'missing_common_factors': list(required),
                'common_rank_eligible': False, 'Q_own_mask_eligible': False,
                'tradeability_and_full_lifecycle_verified': False}
        ranks, common, excluded, references = industry_ranks(active, sectors, required, minimum)
        q_ranks, q_known, q_excluded, q_references = industry_ranks(active, sectors, ['Q'], minimum)
        for cik in members:
            statuses[cik]['common_rank_eligible'] = cik in common
            statuses[cik]['Q_own_mask_eligible'] = cik in q_known
            statuses[cik]['industry_reference_exclusion'] = excluded.get(cik)
            statuses[cik]['Q_industry_reference_exclusion'] = q_excluded.get(cik)
        allocations = {}
        for name, spec in protocol['candidates'].items():
            scores = {cik: sum((D(weight) * ranks[factor][cik] for factor, weight in spec['components'].items()), ZERO) for cik in common}
            allocations[name] = selection(scores, members, all_symbols)
            allocations[name]['scores'] = {c: str(v) for c, v in scores.items()}
        for factor in required:
            name = factor + '_only_common'
            allocations[name] = selection(ranks[factor], members, all_symbols)
        allocations['Q_only_all_known'] = selection(q_ranks['Q'], members, all_symbols)
        gross = D(min(len(common), 50)) * D('0.02')
        ew = dict.fromkeys(all_symbols, ZERO)
        if common:
            for cik in common:
                each = (gross / D(len(common)) / D(len(members[cik]))).quantize(D('1e-18'), rounding=ROUND_FLOOR)
                for symbol in members[cik]:
                    ew[symbol] = each
        allocations['equal_weight_common'] = {'selected_issuers': sorted(common), 'ranking': None,
            'weights': {s: str(w) for s, w in ew.items()}, 'target_gross': str(sum(ew.values()))}
        for name, symbol, target in [('SPY_matched_target_gross', 'SPY', gross),
                                     ('SPY_full_monthly', 'SPY', D(1)), ('QQQ_full_monthly', 'QQQ', D(1))]:
            weights = dict.fromkeys(all_symbols, '0')
            weights[symbol] = str(target)
            allocations[name] = {'selected_issuers': [], 'ranking': None, 'weights': weights, 'target_gross': str(target)}
        if len(statuses) != 500 or any(sum(D(w) for w in a['weights'].values()) > 1 for a in allocations.values()):
            raise ValueError('Issuer denominator or no-leverage invariant violated')
        for name in list(protocol['candidates']) + [k + '_only_common' for k in required]:
            if D(allocations[name]['target_gross']) != gross:
                raise ValueError('Common-cohort planned budgets differ')
        if not ZERO <= gross - D(allocations['equal_weight_common']['target_gross']) < D('1e-14'):
            raise ValueError('Equal-weight rounding budget violated')
        output[day] = {'asof': asof.isoformat(), 'execution_session': str(next_session.date()),
            'execute_at': calendar.loc[next_session, 'open'].isoformat(),
            'historical_issuer_states': statuses, 'common_rank_eligible_issuers': sorted(common),
            'Q_own_mask_eligible_issuers': sorted(q_known), 'industry_reference_counts': references,
            'Q_industry_reference_counts': q_references,
            'common_percentiles': {k: {c: str(v) for c, v in ranks[k].items()} for k in required},
            'Q_own_mask_percentiles': {c: str(v) for c, v in q_ranks['Q'].items()},
            'allocations': allocations, 'common_target_gross': str(gross),
            'security_execution_admitted': False, 'historical_target_intents_not_fills': True}
    save(folder / 'decisions.json', output)
    counts = Counter()
    for row in output.values():
        counts['issuer_states'] += len(row['historical_issuer_states'])
        counts['common_eligible_issuer_decisions'] += len(row['common_rank_eligible_issuers'])
        counts['Q_own_mask_eligible_issuer_decisions'] += len(row['Q_own_mask_eligible_issuers'])
        counts['target_vectors'] += len(row['allocations'])
    save(folder / 'summary.json', {'formed_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'HISTORICAL_TARGET_INTENTS_PENDING_EXECUTION_INPUT_ADMISSION', 'counts': dict(counts),
        'decision_count': len(output), 'common_eligible_count_range': [min(len(r['common_rank_eligible_issuers']) for r in output.values()), max(len(r['common_rank_eligible_issuers']) for r in output.values())],
        'strategies_and_controls': sorted(next(iter(output.values()))['allocations']),
        'new_account_returns_computed': False, 'orders_enabled': False})
    if sha(__file__) != implementation['code_sha256']:
        raise ValueError('Formation implementation changed during calculation')
    save(folder / 'seal.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'decisions_sha256': sha(folder / 'decisions.json'),
        'code_sha256': sha(__file__), 'source_hashes': protocol['sources'],
        'prices_or_returns_loaded': False, 'independent_oos_verified': False, 'orders_enabled': False})
    print({'decisions': len(output), **counts, 'common_eligible_range': [min(len(r['common_rank_eligible_issuers']) for r in output.values()), max(len(r['common_rank_eligible_issuers']) for r in output.values())]})


if __name__ == '__main__':
    form()
