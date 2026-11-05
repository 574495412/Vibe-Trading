"""Same-mask sector ranks and redundancy, with no account-return inputs."""
from collections import defaultdict
from fractions import Fraction
from itertools import combinations
import pandas as pd
from .readiness_v2 import HERE, PREVIOUS, read, save, sha


def normalized(rows, fields):
    groups = defaultdict(list)
    for cik, row in rows.items():
        if row['sector'] and not row['excluded'] and all(row['values'][field] is not None for field in fields):
            groups[row['sector']].append(cik)
    ranks = {key: {} for key in fields}
    for members in groups.values():
        if len(members) < 10: continue
        for key in fields:
            ties = defaultdict(list)
            for cik in members: ties[Fraction(rows[cik]['values'][key])].append(cik)
            offset = 0
            for value, ids in sorted(ties.items()):
                percentile = Fraction(2 * offset + len(ids) + 1, 2 * (len(members) + 1))
                for cik in ids: ranks[key][cik] = str(percentile)
                offset += len(ids)
    return ranks


def run():
    inputs = read(HERE / 'features.json'); protocol = read(HERE / 'factor_protocol.json')
    previous = read(PREVIOUS / 'formation/decisions.json')
    annual = read(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')
    fields = ['EQ', 'SQ', 'Q', 'C', 'M12']
    output, pair_results, coverage, sector_counts = {}, defaultdict(list), {}, defaultdict(lambda: defaultdict(int))
    for day, states in inputs.items():
        rows = {}
        coverage[day] = {key: sum(row['values'][key] is not None for row in states.values()) for key in ['EQ', 'SQ']}
        for cik, row in states.items():
            if cik not in protocol['issuer_members']: continue
            prior = previous[day]['issuer_states'][cik]
            rows[cik] = {'sector': row['sector'], 'excluded': prior['eligibility_exclusion'], 'values': {
                **row['values'], 'Q': annual[day][cik]['values']['Q'], 'C': annual[day][cik]['values']['C'],
                'M12': prior['values']['M12']}}
            for key in ['EQ', 'SQ']: sector_counts[row['sector']][key] += row['values'][key] is not None
        common = normalized(rows, fields)
        output[day] = {'all_five_common_issuers_after_sector_minimum': len(common['EQ']), 'ranks': common}
        for a, b in combinations(fields, 2):
            ranked = normalized(rows, [a, b])
            ids = sorted(ranked[a]); correlation = None
            if len(ids) >= 30:
                frame = pd.DataFrame({key: [float(Fraction(ranked[key][c])) for c in ids] for key in [a, b]})
                if frame[a].nunique() > 1 and frame[b].nunique() > 1:
                    correlation = float(frame[a].corr(frame[b]))
            pair_results[a + '__' + b].append({'date': day, 'common_issuers': len(ids), 'sector_rank_correlation': correlation})
    dependence = {}
    for pair, rows in pair_results.items():
        correlations = pd.Series([r['sector_rank_correlation'] for r in rows if r['sector_rank_correlation'] is not None], dtype=float)
        dependence[pair] = {'dates': rows, 'median': float(correlations.median()) if len(correlations) else None,
            'minimum': float(correlations.min()) if len(correlations) else None,
            'maximum': float(correlations.max()) if len(correlations) else None}
    common_counts = [row['all_five_common_issuers_after_sector_minimum'] for row in output.values()]
    save(HERE / 'sector_ranks.json', output)
    result = {'status': 'QUARTERLY_INPUT_COVERAGE_AND_REDUNDANCY_NOT_ALPHA_EVIDENCE',
        'per_date_coverage': coverage, 'sector_coverage_issuer_months': dict(sector_counts),
        'all_five_common_range_after_sector_minimum': [min(common_counts), max(common_counts)],
        'dependence': dependence, 'rank_definition': 'Exact tied rational percentile within each fixed2022sector; pair-specific common eligibility andminimum10 per sector. Pearson correlation of these sector-normalized ranks.',
        'features_sha256': sha(HERE / 'features.json'), 'sector_ranks_sha256': sha(HERE / 'sector_ranks.json'),
        'sources': {str(PREVIOUS / 'formation/decisions.json'): sha(PREVIOUS / 'formation/decisions.json'),
                    str(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json'): sha(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')},
        'returns_loaded': False, 'new_portfolio_returns_computed': False, 'orders_enabled': False}
    save(HERE / 'diagnostics.json', result)
    print({'common_range': result['all_five_common_range_after_sector_minimum'],
           'median_correlations': {k: v['median'] for k, v in dependence.items()}})


if __name__ == '__main__': run()
