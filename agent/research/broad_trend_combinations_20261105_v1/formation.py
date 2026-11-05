"""Frozen price-trend/quality target construction; no portfolio returns."""
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
import numpy as np
import pandas as pd
from .register import HERE, PRIOR, read, save, sha
from .features import calculate
from ..broad_cash_combinations_20261105_v1.formation_v2 import rank_exact, blend_exact
from ..broad_cash_combinations_20261105_v1.formation import selection
from ..us_factor_promotion_20261104.historical_execution import calendar


def price_panels():
    protocol = read(HERE / 'protocol.json')
    data = HERE.parent / 'broad_price_units_20261105_v1'
    symbols = sorted(s for group in protocol['issuer_members'].values() for s in group) + protocol['unlinked_labels_retained']
    quotes = pd.read_parquet(data / 'nominal_price_candidates.parquet')
    raw = pd.read_parquet(data / 'release_subset.parquet', columns=['ticker', 'date', 'volume'])
    raw['date'] = raw['date'].dt.strftime('%Y-%m-%d')
    merged = quotes.merge(raw, left_on=['package_label', 'date'], right_on=['ticker', 'date'], validate='one_to_one')
    dates = pd.DatetimeIndex(calendar().loc['2022-01-01':'2026-09-30'].index)
    # Include an earlier actual-session warmup than calendar()'s2022 start.
    import exchange_calendars as xcals
    dates = xcals.get_calendar('XNYS', start='2020-01-01', end='2026-10-02').schedule.loc[:'2026-09-30'].index
    close = merged.pivot(index='date', columns='historical_symbol', values='nominal_candidate_close')
    volume = merged.pivot(index='date', columns='historical_symbol', values='volume')
    close.index = pd.to_datetime(close.index); volume.index = pd.to_datetime(volume.index)
    close = close.reindex(index=dates, columns=symbols).astype(float)
    volume = volume.reindex(index=dates, columns=symbols).astype(float)
    split = close * 0 + 1; split[:] = 1
    structural = close * 0 == 1
    history = read(data / 'normalization_plan.json')['adjustment_histories_as_published']
    event_records = []
    for e in read(data / 'action_leads.json')['events']:
        if e['date'] > '2026-09-30':
            continue
        s = e['symbol']; entries = [a for a in history[s] if a['date'] == e['date']]
        ratio = Decimal(entries[0]['numerator']) / Decimal(entries[0]['denominator']) if len(entries) == 1 else None
        session = dates[dates >= pd.Timestamp(e['date'])][0]
        simple = ratio is not None and ratio >= 2 and ratio == int(ratio)
        if simple:
            split.loc[session, s] = float(ratio)
        else:
            structural.loc[session, s] = True
        event_records.append({'symbol': s, 'source_date': e['date'], 'session': str(session.date()),
            'kind': 'INTEGER_FORWARD_SPLIT_MODEL' if simple else 'STRUCTURAL_BREAK_UNKNOWN_PRICE_RETURN',
            'ratio': str(ratio) if ratio is not None else None})
    return close, volume, split, structural, event_records


def run():
    protocol = read(HERE / 'protocol.json')
    for p, expected in protocol['sources'].items():
        assert sha(p) == expected, p
    folder = HERE / 'formation'; folder.mkdir(exist_ok=False)
    save(folder / 'implementation_seal.json', {'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'code': {str(p): sha(p) for p in [HERE / 'features.py', HERE / 'formation.py',
            PRIOR / 'formation.py', PRIOR / 'formation_v2.py']}, 'protocol_sha256': sha(HERE / 'protocol.json'),
        'new_portfolio_returns_computed': False})
    close, volume, split, structural, event_records = price_panels()
    values = calculate(close, volume, split, structural)
    prior = read(PRIOR / 'formation_v2/decisions.json')
    members, sectors = protocol['issuer_members'], protocol['issuer_sectors']
    symbols = list(close.columns) + ['SPY', 'QQQ']
    output, diagnostics = {}, Counter()
    for day, record in prior.items():
        at = pd.Timestamp(day)
        issuer = {}
        for cik, classes in members.items():
            old = record['historical_issuer_states'][cik]
            known_prices = all(bool(values['known'].loc[at, s]) for s in classes)
            vals = {k: float(np.mean([values[k].loc[at, s] for s in classes])) if known_prices else None for k in ['M', 'V', 'R']}
            vals['Q'] = old['raw_values']['Q']
            issuer[cik] = {'symbols': classes, 'sector': sectors[cik], 'values': vals,
                'price_known': known_prices, 'lifecycle_exclusion': old['lifecycle_exclusion'],
                'price_missing_classes': [s for s in classes if not values['complete_prices'].loc[at, s]],
                'recent_structural_break_classes': [s for s in classes if values['recent_nonsimple_action'].loc[at, s]],
                'financial_accession': old['accession'], 'financial_source_state': old['source_state']}
        for symbol in protocol['unlinked_labels_retained']:
            issuer['UNLINKED:' + symbol] = {'symbols': [symbol], 'sector': None, 'values': dict.fromkeys(['M', 'V', 'R', 'Q']),
                'price_known': False, 'lifecycle_exclusion': 'UNLINKED_ISSUER'}
        active = {c: r for c, r in issuer.items() if not r['lifecycle_exclusion']}
        common = {c for c, r in active.items() if all(r['values'][k] is not None for k in ['M', 'V', 'R', 'Q'])}
        counts = Counter(sectors[c] for c in common)
        common = {c for c in common if counts[sectors[c]] >= 10}
        ranks = {k: rank_exact({c: issuer[c]['values'][k] for c in common}) for k in ['M', 'V', 'R']}
        ranks['Q'] = {}
        for sector in set(sectors.values()):
            group = {c: issuer[c]['values']['Q'] for c in common if sectors[c] == sector}
            ranks['Q'].update(rank_exact(group))
        m_own = rank_exact({c: r['values']['M'] for c, r in active.items() if r['price_known']})
        q_own = {c: v for c, v in record['Q_own_mask_percentiles'].items()}
        from fractions import Fraction
        q_own = {c: Fraction(v) for c, v in q_own.items()}
        allocations = {}
        for name, spec in protocol['candidates'].items():
            scores = blend_exact(ranks, spec['components'])
            allocations[name] = selection(scores, members, symbols)
        for key in ranks:
            allocations[key + '_only_common'] = selection(ranks[key], members, symbols)
        allocations['M_all_known'] = selection(m_own, members, symbols)
        allocations['Q_all_known'] = selection(q_own, members, symbols)
        gross = Decimal(min(50, len(common))) * Decimal('.02')
        ew = dict.fromkeys(symbols, Decimal(0))
        for c in common:
            each = (gross / len(common) / len(members[c])).quantize(Decimal('1e-18'), rounding=ROUND_FLOOR)
            for s in members[c]:
                ew[s] = each
        allocations['equal_weight_common'] = {'selected_issuers': sorted(common), 'ranking': None,
            'weights': {s: str(v) for s, v in ew.items()}, 'target_gross': str(sum(ew.values()))}
        for name, s in [('SPY_full_monthly', 'SPY'), ('SPY_matched_target_gross', 'SPY'), ('QQQ_full_monthly', 'QQQ')]:
            weights = dict.fromkeys(symbols, '0'); weights[s] = str(gross if name == 'SPY_matched_target_gross' else Decimal(1))
            allocations[name] = {'selected_issuers': [], 'ranking': None, 'weights': weights, 'target_gross': weights[s]}
        for cik, row in issuer.items():
            row['common_eligible'] = cik in common
        assert len(issuer) == 500 and len(allocations) == 13
        output[day] = {'asof': record['asof'], 'execution_session': record['execution_session'], 'execute_at': record['execute_at'],
            'issuer_states': issuer, 'common_eligible': sorted(common), 'common_count': len(common),
            'ranks': {k: {c: str(v) for c, v in r.items()} for k, r in ranks.items()},
            'M_own_ranks': {c: str(v) for c, v in m_own.items()}, 'Q_own_ranks': {c: str(v) for c, v in q_own.items()},
            'allocations': allocations, 'security_execution_verified': False}
        diagnostics.update(issuer_states=len(issuer), common_eligible=len(common), target_vectors=len(allocations))
    save(folder / 'decisions.json', output)
    save(folder / 'feature_events.json', event_records)
    save(folder / 'summary.json', {'counts': dict(diagnostics), 'common_count_range': [min(x['common_count'] for x in output.values()), max(x['common_count'] for x in output.values())],
        'source_price_rows': int(close.size), 'new_portfolio_returns_computed': False, 'orders_enabled': False})
    save(folder / 'seal.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'decisions_sha256': sha(folder / 'decisions.json'),
        'implementation_seal_sha256': sha(folder / 'implementation_seal.json'), 'events_sha256': sha(folder / 'feature_events.json'),
        'orders_enabled': False})
    print(read(folder / 'summary.json'))


if __name__ == '__main__':
    run()
