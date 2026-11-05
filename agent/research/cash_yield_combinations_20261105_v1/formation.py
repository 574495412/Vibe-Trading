"""Causal valuation/quality and trend-confirmed valuation target intents."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from .register import HERE, INPUTS, PREVIOUS, read, save, sha
from ..broad_cash_combinations_20261105_v1.formation_v2 import rank_exact, blend_exact
from ..broad_cash_combinations_20261105_v1.formation import selection


def restricted(symbols, asof, restrictions):
    return any(r['symbol'] in symbols and r['effective_date'] <= asof.date().isoformat()
               and datetime.fromisoformat(r['research_available_at']) <= asof for r in restrictions)


def allocations(issuers, members, sectors, symbols, minimum=10):
    active = {c: r for c, r in issuers.items() if not r.get('eligibility_exclusion') and c in members}
    common = {c for c, r in active.items() if all(r['values'][k] is not None for k in ['OCFY', 'Q', 'M12'])}
    counts = Counter(sectors[c] for c in common)
    common = {c for c in common if counts[sectors[c]] >= minimum}
    ranks = {'OCFY': {}, 'Q': {}, 'M12': rank_exact({c: active[c]['values']['M12'] for c in common})}
    own = {'OCFY': {}, 'Q': {}, 'M12': rank_exact({c: r['values']['M12'] for c, r in active.items() if r['values']['M12'] is not None})}
    for sector in set(sectors.values()):
        for k in ['OCFY', 'Q']:
            ranks[k].update(rank_exact({c: active[c]['values'][k] for c in common if sectors[c] == sector}))
            group = {c: r['values'][k] for c, r in active.items() if sectors[c] == sector and r['values'][k] is not None}
            if len(group) >= minimum: own[k].update(rank_exact(group))
    positive = {c for c in common if Decimal(str(active[c]['values']['M12'])) > 0}
    result = {'cash_yield_quality_blend': selection(blend_exact(ranks, {'OCFY': '.5', 'Q': '.5'}), members, symbols),
              'cash_yield_trend_confirmation': selection({c: ranks['OCFY'][c] for c in positive}, members, symbols)}
    for k in ['OCFY', 'Q', 'M12']:
        result[k + '_only_common'] = selection(ranks[k], members, symbols)
        result[k + '_all_known'] = selection(own[k], members, symbols)
    result['Q_positive_trend_common'] = selection({c: ranks['Q'][c] for c in positive}, members, symbols)
    result['M12_positive_common'] = selection({c: ranks['M12'][c] for c in positive}, members, symbols)
    target_gross = Decimal(min(50, len(common))) * Decimal('.02')
    total_market = sum(Decimal(active[c]['market_value_proxy']) for c in common)
    for name in ['equal_weight_common', 'market_proxy_weight_common']:
        weights = dict.fromkeys(symbols, Decimal(0))
        for cik in common:
            issuer_weight = target_gross / len(common) if name == 'equal_weight_common' else (
                target_gross * Decimal(active[cik]['market_value_proxy']) / total_market)
            each = (issuer_weight / len(members[cik])).quantize(Decimal('1e-18'), rounding=ROUND_FLOOR)
            for symbol in members[cik]: weights[symbol] = each
        result[name] = {'selected_issuers': sorted(common), 'ranking': None,
                        'weights': {s: str(w) for s, w in weights.items()}, 'target_gross': str(sum(weights.values()))}
    for name, symbol, gross in [('SPY_full_monthly', 'SPY', '1'), ('QQQ_full_monthly', 'QQQ', '1'),
        ('SPY_gross_cash_yield_quality_blend', 'SPY', result['cash_yield_quality_blend']['target_gross']),
        ('SPY_gross_cash_yield_trend_confirmation', 'SPY', result['cash_yield_trend_confirmation']['target_gross'])]:
        weights = dict.fromkeys(symbols, '0'); weights[symbol] = gross
        result[name] = {'selected_issuers': [], 'ranking': None, 'weights': weights, 'target_gross': gross}
    assert len(result) == 16
    return result, common, positive, ranks, own


def run():
    p = read(HERE / 'protocol.json')
    for path, h in p['sources'].items(): assert sha(path) == h, path
    folder = HERE / 'formation'; folder.mkdir(exist_ok=False)
    save(folder / 'implementation_seal.json', {'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'code_sha256': sha(__file__),
        'test_sha256': sha(HERE / 'test_formation.py'), 'new_portfolio_returns_computed': False})
    values = read(INPUTS / 'features.json'); prior = read(PREVIOUS / 'formation/decisions.json')
    financial = read(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')
    members, sectors = p['issuer_members'], p['issuer_sectors']
    symbols = sorted(s for group in members.values() for s in group) + p['unlinked_labels_retained'] + ['SPY', 'QQQ']
    output, counts = {}, Counter()
    for day, old in prior.items():
        asof = datetime.fromisoformat(old['asof']); issuers = {}
        for cik, classes in members.items():
            raw = values[day][cik]; earlier = old['issuer_states'][cik]
            exclusion = earlier['lifecycle_exclusion']
            if restricted(classes, asof, p['known_new_buy_restrictions']): exclusion = 'disclosed_ordinary_exchange_trading_restriction'
            issuers[cik] = {'symbols': classes, 'sector': sectors[cik], 'values': {
                'OCFY': raw['values']['OCFY'], 'Q': financial[day][cik]['values']['Q'], 'M12': earlier['values']['M12']},
                'market_value_proxy': raw['market_value_proxy'], 'eligibility_exclusion': exclusion,
                'financial_accession': raw['annual_accession'], 'share_accession': raw['reported_shares'].get('accession')}
        for symbol in p['unlinked_labels_retained']:
            issuers['UNLINKED:' + symbol] = {'symbols': [symbol], 'sector': None, 'values': dict.fromkeys(['OCFY', 'Q', 'M12']),
                'market_value_proxy': None, 'eligibility_exclusion': 'UNLINKED_ISSUER'}
        result, common, positive, ranks, own = allocations(issuers, members, sectors, symbols)
        for c, row in issuers.items(): row.update(common_eligible=c in common, positive_M12_common=c in positive)
        output[day] = {'asof': old['asof'], 'execute_at': old['execute_at'], 'execution_session': old['execution_session'],
            'issuer_states': issuers, 'common_eligible': sorted(common), 'positive_M12_common': sorted(positive),
            'common_count': len(common), 'allocations': result,
            'ranks': {k: {c: str(v) for c, v in r.items()} for k, r in ranks.items()},
            'own_ranks': {k: {c: str(v) for c, v in r.items()} for k, r in own.items()},
            'security_execution_verified': False}
        counts.update(issuer_states=len(issuers), target_vectors=len(result), common_eligible=len(common))
    save(folder / 'decisions.json', output)
    save(folder / 'summary.json', {'counts': dict(counts),
        'common_count_range': [min(r['common_count'] for r in output.values()), max(r['common_count'] for r in output.values())],
        'positive_M12_common_count_range': [min(len(r['positive_M12_common']) for r in output.values()), max(len(r['positive_M12_common']) for r in output.values())],
        'new_portfolio_returns_computed': False, 'orders_enabled': False})
    save(folder / 'seal.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'decisions_sha256': sha(folder / 'decisions.json'),
        'implementation_seal_sha256': sha(folder / 'implementation_seal.json'), 'orders_enabled': False})
    print(read(folder / 'summary.json'))


if __name__ == '__main__': run()
