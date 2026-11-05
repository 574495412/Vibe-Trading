"""Independent normalized ranks, candidate membership and full target vectors."""
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from fractions import Fraction
from .register import HERE, INPUTS, PREVIOUS, read, save, sha


def ranks(values):
    ordered = sorted(Decimal(str(v)) for v in values.values())
    return {c: Fraction(bisect_left(ordered, Decimal(str(v))) + 1 + bisect_right(ordered, Decimal(str(v))), 2 * (len(ordered) + 1))
            for c, v in values.items()}


def run():
    p = read(HERE / 'protocol.json'); targets = read(HERE / 'formation/decisions.json')
    seal = read(HERE / 'formation/seal.json')
    assert sha(HERE / 'formation/decisions.json') == seal['decisions_sha256']
    assert sha(HERE / 'protocol.json') == seal['protocol_sha256']
    raw = read(INPUTS / 'features.json'); old = read(PREVIOUS / 'formation/decisions.json')
    financial = read(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')
    members, sectors = p['issuer_members'], p['issuer_sectors']; counts = Counter()
    symbols = sorted(s for v in members.values() for s in v) + p['unlinked_labels_retained'] + ['SPY', 'QQQ']
    for day, result in targets.items():
        assert result['asof'] == old[day]['asof'] and result['execute_at'] == old[day]['execute_at']
        values, active = {}, set()
        for cik, classes in members.items():
            values[cik] = {'OCFY': raw[day][cik]['values']['OCFY'], 'Q': financial[day][cik]['values']['Q'],
                           'M12': old[day]['issuer_states'][cik]['values']['M12']}
            exclusion = old[day]['issuer_states'][cik]['lifecycle_exclusion']
            for restriction in p['known_new_buy_restrictions']:
                if (restriction['symbol'] in classes and restriction['effective_date'] <= day
                        and datetime.fromisoformat(restriction['research_available_at']) <= datetime.fromisoformat(result['asof'])):
                    exclusion = 'disclosed_ordinary_exchange_trading_restriction'
            if exclusion is None: active.add(cik)
            actual = result['issuer_states'][cik]
            assert actual['values'] == values[cik] and actual['eligibility_exclusion'] == exclusion
            assert actual['market_value_proxy'] == raw[day][cik]['market_value_proxy']
            counts['issuer_states_checked'] += 1
        eligible = {c for c in active if all(v is not None for v in values[c].values())}
        sizes = Counter(sectors[c] for c in eligible)
        eligible = {c for c in eligible if sizes[sectors[c]] >= 10}
        assert sorted(eligible) == result['common_eligible']
        positive = {c for c in eligible if Decimal(str(values[c]['M12'])) > 0}
        assert sorted(positive) == result['positive_M12_common']
        common = {'OCFY': {}, 'Q': {}, 'M12': ranks({c: values[c]['M12'] for c in eligible})}
        own = {'OCFY': {}, 'Q': {}, 'M12': ranks({c: values[c]['M12'] for c in active if values[c]['M12'] is not None})}
        for sector in set(sectors.values()):
            for key in ['OCFY', 'Q']:
                common[key].update(ranks({c: values[c][key] for c in eligible if sectors[c] == sector}))
                reference = {c: values[c][key] for c in active if sectors[c] == sector and values[c][key] is not None}
                if len(reference) >= 10: own[key].update(ranks(reference))
        for label, expected in [('ranks', common), ('own_ranks', own)]:
            assert {k: {c: str(v) for c, v in r.items()} for k, r in expected.items()} == result[label]
        scores = {'cash_yield_quality_blend': {c: (common['OCFY'][c] + common['Q'][c]) / 2 for c in eligible},
                  'cash_yield_trend_confirmation': {c: common['OCFY'][c] for c in positive},
                  'Q_positive_trend_common': {c: common['Q'][c] for c in positive},
                  'M12_positive_common': {c: common['M12'][c] for c in positive}}
        for key in common:
            scores[key + '_only_common'] = common[key]
            scores[key + '_all_known'] = own[key]
        expected_allocations = {}
        for name, score in scores.items():
            ordered = sorted(score, key=lambda c: (-score[c], c)); selected = ordered[:50]
            weights = dict.fromkeys(symbols, Decimal(0))
            for c in selected:
                for symbol in members[c]: weights[symbol] = Decimal('.02') / len(members[c])
            expected_allocations[name] = weights
            actual = result['allocations'][name]
            assert actual['ranking'] == ordered and actual['selected_issuers'] == selected
        gross = Decimal('.02') * min(50, len(eligible))
        total = sum(Decimal(raw[day][c]['market_value_proxy']) for c in eligible)
        for name in ['equal_weight_common', 'market_proxy_weight_common']:
            weights = dict.fromkeys(symbols, Decimal(0))
            for c in eligible:
                amount = gross / len(eligible) if name == 'equal_weight_common' else gross * Decimal(raw[day][c]['market_value_proxy']) / total
                for symbol in members[c]: weights[symbol] = (amount / len(members[c])).quantize(Decimal('1e-18'), rounding=ROUND_FLOOR)
            expected_allocations[name] = weights
            assert result['allocations'][name]['selected_issuers'] == sorted(eligible)
        for name, symbol in [('SPY_full_monthly', 'SPY'), ('QQQ_full_monthly', 'QQQ')]:
            w = dict.fromkeys(symbols, Decimal(0)); w[symbol] = Decimal(1); expected_allocations[name] = w
        for candidate in p['candidates']:
            w = dict.fromkeys(symbols, Decimal(0)); w['SPY'] = sum(expected_allocations[candidate].values())
            expected_allocations['SPY_gross_' + candidate] = w
        assert set(expected_allocations) == set(result['allocations']) == set(p['candidates']) | set(p['controls'])
        for name, expected in expected_allocations.items():
            actual = result['allocations'][name]
            assert set(expected) == set(actual['weights'])
            assert all(Decimal(actual['weights'][s]) == expected[s] for s in symbols)
            assert Decimal(actual['target_gross']) == sum(expected.values()) <= 1
            counts['target_vectors_checked'] += 1; counts['weights_checked'] += len(symbols)
        for symbol in p['unlinked_labels_retained']:
            assert not result['issuer_states']['UNLINKED:' + symbol]['common_eligible']
            assert all(Decimal(a['weights'][symbol]) == 0 for a in result['allocations'].values())
    save(HERE / 'formation/verification.json', {'status': 'PASS_INDEPENDENT_VALUATION_RANKS_AND_TARGETS',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'counts': dict(counts),
        'code_sha256': sha(__file__), 'decisions_sha256': sha(HERE / 'formation/decisions.json'),
        'new_portfolio_returns_computed': False, 'orders_enabled': False})
    print(dict(counts))


if __name__ == '__main__': run()
