"""Independent endpoint/peak calculations and rational allocation audit."""
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from fractions import Fraction
import math
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from .register import HERE, read, save, sha

CASH = HERE.parent / 'broad_cash_combinations_20261105_v1'


def ranks(values):
    ordered = sorted(Decimal(str(x)) for x in values.values())
    return {c: Fraction(bisect_left(ordered, Decimal(str(v))) + bisect_right(ordered, Decimal(str(v))) + 1,
        2 * (len(ordered) + 1)) for c, v in values.items()}


def run():
    protocol = read(HERE / 'protocol.json'); decisions = read(HERE / 'formation/decisions.json')
    seal = read(HERE / 'formation/seal.json')
    assert sha(HERE / 'formation/decisions.json') == seal['decisions_sha256']
    assert sha(HERE / 'protocol.json') == seal['protocol_sha256']
    for p, digest in read(HERE / 'formation/implementation_seal.json')['code'].items():
        assert sha(p) == digest
    for p, digest in read(HERE / 'formation/implementation_seal.json')['financial_state_source'].items():
        assert sha(p) == digest
    source = HERE.parent / 'broad_price_units_20261105_v1'
    quotes = pd.read_parquet(source / 'nominal_price_candidates.parquet')
    volumes = pd.read_parquet(source / 'release_subset.parquet', columns=['ticker', 'date', 'volume'])
    volumes['date'] = volumes['date'].dt.strftime('%Y-%m-%d')
    merged = quotes.merge(volumes, left_on=['package_label', 'date'], right_on=['ticker', 'date'], validate='one_to_one')
    dates = xcals.get_calendar('XNYS', start='2020-01-01', end='2026-10-02').schedule.loc[:'2026-09-30'].index
    members, sectors = protocol['issuer_members'], protocol['issuer_sectors']
    symbols = sorted(s for group in members.values() for s in group) + protocol['unlinked_labels_retained']
    prices = {}; valid = {}
    for symbol, group in merged.groupby('historical_symbol'):
        by_date = group.set_index(pd.to_datetime(group.date)).reindex(dates)
        prices[symbol] = by_date.nominal_candidate_close.astype(float).to_numpy()
        v = by_date.volume.astype(float).to_numpy()
        valid[symbol] = np.isfinite(prices[symbol]) & (prices[symbol] > 0) & np.isfinite(v) & (v > 0)
    history = read(source / 'normalization_plan.json')['adjustment_histories_as_published']
    action_dates = {s: {} for s in symbols}
    for event in read(source / 'action_leads.json')['events']:
        if event['date'] > '2026-09-30':
            continue
        symbol = event['symbol']
        found = [a for a in history[symbol] if a['date'] == event['date']]
        ratio = Fraction(found[0]['numerator'], found[0]['denominator']) if len(found) == 1 else None
        action_dates[symbol][int(dates.searchsorted(pd.Timestamp(event['date'])))] = float(ratio) if ratio and ratio >= 2 and ratio.denominator == 1 else None
    prior = read(CASH / 'formation_v2/decisions.json')
    count = Counter(); maximum_relative_error = 0.
    for day, record in decisions.items():
        t = dates.get_loc(pd.Timestamp(day)); class_values = {}
        for s in symbols:
            if not valid[s][t - 252:t + 1].all() or any(ratio is None and t - 252 < k <= t for k, ratio in action_dates[s].items()):
                class_values[s] = None
                continue
            p = prices[s]
            split_product = math.prod(ratio for k, ratio in action_dates[s].items() if ratio is not None and t - 252 < k <= t - 21)
            momentum = p[t - 21] / p[t - 252] * split_product - 1
            shorter_split = math.prod(ratio for k, ratio in action_dates[s].items() if ratio is not None and t - 126 < k <= t - 21)
            medium = p[t - 21] / p[t - 126] * shorter_split - 1
            # Express every historical close in current share units using only
            # splits between that close and this decision, then take its peak.
            peak = max(p[k] / math.prod(r for j, r in action_dates[s].items() if r is not None and k < j <= t)
                for k in range(t - 251, t + 1))
            class_values[s] = {'S': medium, 'H': p[t] / peak, 'M12': momentum}
        active = {}; all_states = record['issuer_states']
        assert len(all_states) == 500
        for cik, classes in members.items():
            actual = all_states[cik]; expected = {}
            for key in ['S', 'H', 'M12']:
                expected[key] = math.fsum(class_values[s][key] for s in classes) / len(classes) if all(class_values[s] is not None for s in classes) else None
                if expected[key] is None:
                    assert actual['values'][key] is None
                else:
                    error = abs(expected[key] - actual['values'][key]) / max(1, abs(expected[key]))
                    maximum_relative_error = max(error, maximum_relative_error)
                    assert error < 1e-9, (day, cik, key, error)
                count['price_factor_states'] += 1
            original = prior[day]['historical_issuer_states'][cik]
            assert actual['values']['C'] == original['raw_values']['C']
            assert actual['lifecycle_exclusion'] == original['lifecycle_exclusion']
            assert actual['financial_accession'] == original['accession']
            if not actual['lifecycle_exclusion']:
                active[cik] = actual['values']
        common = {c for c, v in active.items() if all(v[k] is not None for k in ['S', 'H', 'C'])}
        sector_counts = Counter(sectors[c] for c in common)
        common = {c for c in common if sector_counts[sectors[c]] >= 10}
        assert sorted(common) == record['common_eligible']
        rr = {k: ranks({c: active[c][k] for c in common}) for k in ['S', 'H', 'M12']}
        rr['C'] = {}
        for sector in set(sectors.values()):
            rr['C'].update(ranks({c: active[c]['C'] for c in common if sectors[c] == sector}))
        assert rr == {k: {c: Fraction(v) for c, v in r.items()} for k, r in record['ranks'].items()}
        own = {key: ranks({c: v[key] for c, v in active.items() if v[key] is not None}) for key in ['S', 'H', 'M12']}
        own['C'] = {}
        for sector in set(sectors.values()):
            values = {c: v['C'] for c, v in active.items() if sectors[c] == sector and v['C'] is not None}
            if len(values) >= 10:
                own['C'].update(ranks(values))
        assert own == {k: {c: Fraction(v) for c, v in r.items()} for k, r in record['own_ranks'].items()}
        scores = {k + '_only_common': rr[k] for k in rr}
        scores.update({k + '_all_price_known': own[k] for k in ['S', 'H', 'M12']})
        scores['C_all_financial_known'] = own['C']
        for name, spec in protocol['candidates'].items():
            scores[name] = {c: sum(Fraction(w) * rr[k][c] for k, w in spec['components'].items()) for c in common}
        all_symbols = symbols + ['SPY', 'QQQ']
        for name, alloc in record['allocations'].items():
            expected_weights = dict.fromkeys(all_symbols, Decimal(0))
            if name in scores:
                order = sorted(scores[name], key=lambda c: (-scores[name][c], c))
                assert alloc['ranking'] == order and alloc['selected_issuers'] == order[:50]
                for c in order[:50]:
                    for s in members[c]:
                        expected_weights[s] = Decimal('.02') / len(members[c])
            elif name == 'equal_weight_common':
                for c in common:
                    for s in members[c]:
                        expected_weights[s] = (Decimal(min(50, len(common))) * Decimal('.02') / len(common) / len(members[c])).quantize(Decimal('1e-18'), rounding=ROUND_FLOOR)
            else:
                assert name in ['SPY_full_monthly', 'SPY_matched_target_gross', 'QQQ_full_monthly']
                expected_weights['QQQ' if name.startswith('QQQ') else 'SPY'] = Decimal(min(50, len(common))) * Decimal('.02') if name == 'SPY_matched_target_gross' else Decimal(1)
            assert expected_weights == {s: Decimal(w) for s, w in alloc['weights'].items()}
            assert sum(expected_weights.values()) <= 1
            count['target_vectors'] += 1
            count['weights'] += len(expected_weights)
        count['issuer_states'] += len(all_states)
    result = {'status': 'PASS_INDEPENDENT_PRICE_FACTOR_AND_TARGET_ARITHMETIC', 'counts': dict(count),
        'maximum_price_characteristic_relative_error': maximum_relative_error, 'code_sha256': sha(__file__),
        'decisions_sha256': sha(HERE / 'formation/decisions.json'), 'new_portfolio_returns_computed': False,
        'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'orders_enabled': False}
    save(HERE / 'formation/verification.json', result)
    print(result)


if __name__ == '__main__':
    run()
