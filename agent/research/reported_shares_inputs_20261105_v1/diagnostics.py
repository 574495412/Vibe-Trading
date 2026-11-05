"""Coverage, concentration and redundancy of new inputs; no return labels."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
import numpy as np
import pandas as pd
from .build import HERE, read, save, sha


def run():
    features = read(HERE / 'features.json'); p = read(HERE / 'protocol.json')
    old = read(HERE.parent / 'trend_structure_combinations_20261105_v1/formation/decisions.json')
    financial = read(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')
    keys = ['OCFY', 'FCFY', 'Q', 'C', 'M12']; dates = []; totals = Counter(); reasons = Counter()
    by_sector = defaultdict(Counter); pairs = defaultdict(list); unique_filings = set(); all_rows = []
    for day, rows in features.items():
        coverage = Counter(); per_date_reasons = Counter(); markets = {}; share_ages = []; observations = []
        for cik, row in rows.items():
            sector = row['sector'] or 'UNKNOWN'; by_sector[sector]['denominator'] += 1
            reason = row['market_proxy_unknown_reason']
            if reason:
                reasons[reason] += 1; per_date_reasons[reason] += 1
            for key in ['OCFY', 'FCFY']:
                known = row['values'][key] is not None
                coverage[key] += known; by_sector[sector][key] += known
            if row['market_value_proxy'] is not None:
                markets[cik] = float(row['market_value_proxy']); coverage['market_value_proxy'] += 1
                by_sector[sector]['market_value_proxy'] += 1
                share_ages.append(row['reported_shares']['age_days'])
                unique_filings.add((cik, row['reported_shares']['accession']))
            if cik in financial[day]:
                values = {k: float(v) if v is not None else np.nan for k, v in row['values'].items()}
                values.update(Q=financial[day][cik]['values']['Q'], C=old[day]['issuer_states'][cik]['values']['C'],
                              M12=old[day]['issuer_states'][cik]['values']['M12'])
                if row.get('lifecycle_exclusion'): values = dict.fromkeys(keys)
                observations.append({'cik': cik, 'sector': sector, **values})
                all_rows.append({'day': day, 'cik': cik, 'symbols': row['symbols'], 'sector': sector, **values})
        ranked = []
        frame = pd.DataFrame(observations).dropna(subset=keys)
        for sector, group in frame.groupby('sector'):
            if len(group) >= 10:
                rank = group.set_index('cik')[keys].rank(method='average') / (len(group) + 1)
                ranked.append(rank)
        ranks = pd.concat(ranked) if ranked else pd.DataFrame(columns=keys)
        correlations = {}
        for a, b in combinations(keys, 2):
            value = float(ranks[a].corr(ranks[b])) if len(ranks) >= 30 else None
            if value is not None and not np.isfinite(value): value = None
            correlations[a + '__' + b] = value
            if value is not None: pairs[a + '__' + b].append(value)
        total_market = sum(markets.values())
        top = sorted(markets.items(), key=lambda x: (-x[1], x[0]))[:10]
        dates.append({'date': day, 'coverage': dict(coverage), 'market_proxy_missing_reasons': dict(per_date_reasons),
            'common_sector_rank_count_all_five_inputs': len(ranks), 'rank_correlations': correlations,
            'known_proxy_total_usd': total_market, 'largest10_fraction_of_known_proxy_total': sum(v for _, v in top) / total_market,
            'largest10_known_proxy_issuers': [{'cik': c, 'symbols': p['issuer_members'][c], 'value': v} for c, v in top],
            'reported_share_age_days': {'minimum': min(share_ages), 'median': float(np.median(share_ages)), 'maximum': max(share_ages)}})
        totals.update(coverage)
    all_frame = pd.DataFrame(all_rows)
    distributions = {}
    for key in ['OCFY', 'FCFY']:
        vals = all_frame[key].dropna()
        distributions[key] = {'minimum': float(vals.min()), 'median': float(vals.median()), 'maximum': float(vals.max()),
                              'negative_count': int((vals < 0).sum()),
                              'largest5': all_frame.nlargest(5, key)[['day', 'cik', 'symbols', key]].to_dict('records')}
    original = read(HERE / 'original_cover_check.json')
    matched = [r for r in original['results'] if any(f['status'] == 'EXACT_ORIGINAL_ENTITYWIDE_MATCH' for f in r['facts'])]
    no_matches = [r for r in original['results'] if not any(f['status'] == 'EXACT_ORIGINAL_ENTITYWIDE_MATCH' for f in r['facts'])]
    result = {'status': 'VALUATION_PROXY_INPUT_DIAGNOSTIC_NOT_ALPHA_EVIDENCE',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'issuer_decision_denominator': len(features) * 500,
        'coverage_counts': dict(totals), 'coverage_fractions': {k: v / (len(features) * 500) for k, v in totals.items()},
        'market_proxy_missing_reasons': dict(reasons), 'sector_coverage': {s: dict(c) for s, c in by_sector.items()},
        'per_date': dates, 'yield_distributions': distributions,
        'sector_rank_correlations_common_all_five': {k: {'median': float(np.median(v)), 'minimum': min(v), 'maximum': max(v)} for k, v in pairs.items()},
        'distinct_share_filings_used_in_market_proxies': len(unique_filings),
        'original_cover_summary': {'filings_checked': len(original['results']), 'filings_with_entitywide_match': len(matched),
            'fact_counts': original['counts'], 'filings_without_entitywide_match': [{'cik': r['cik'], 'accession': r['accession']} for r in no_matches]},
        'scope_limits': ['Current SEC extraction vintage with filing clocks, not a historical API snapshot.',
            'Reported-share proxy ignores undisclosed buybacks and issuance after the measurement date.',
            'Missing multi-class companies include large index members; known-proxy concentration is not S&P500 concentration.',
            'Original cover checks apply to retained anchor annual filings, not every quarterly point selected in45decisions.',
            'Correlation uses the narrower all-five-input common sector mask; not the OCFY standalone coverage.',
            'No new strategy returns, account selection or admission has been computed.'],
        'code_sha256': sha(__file__), 'features_sha256': sha(HERE / 'features.json'), 'orders_enabled': False}
    save(HERE / 'diagnostics.json', result)
    print({k: result[k] for k in ['coverage_counts', 'coverage_fractions', 'market_proxy_missing_reasons', 'sector_rank_correlations_common_all_five']})


if __name__ == '__main__': run()
