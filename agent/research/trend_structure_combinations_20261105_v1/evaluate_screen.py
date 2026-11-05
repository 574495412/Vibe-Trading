"""Apply frozen economic gates and report descriptive factor/account diagnostics."""
from datetime import datetime, timezone
from fractions import Fraction
from itertools import combinations
import numpy as np
from .register import HERE, read, save, sha
from ..broad_trend_combinations_20261105_v1.evaluate_screen import uncertainty


def account_path(name, cost, case='standard'):
    return HERE / 'screen_v1' / (case + '__' + cost + '__' + name + '.json')


def verify_period_metrics(account):
    """Check calendar/holdout arithmetic directly from independently audited NAVs."""
    summary = account['summary']
    if not summary['full_window']:
        assert summary['metrics'] is None
        return
    curve = account['curve']; metrics = summary['metrics']
    ends = {}
    for row in curve:
        ends[row['date'][:4]] = float(row['equity'])
    previous = 100000.
    for year, ending in sorted(ends.items()):
        assert abs(ending / previous - 1 - metrics['calendar_returns'][year]) < 1e-12
        previous = ending
    assert abs(ends['2026'] / ends['2024'] - 1 - metrics['holdout_return']) < 1e-12
    assert abs(np.mean([float(r['gross']) for r in curve]) - metrics['average_gross']) < 1e-12


def exposures(account, protocol):
    sectors = {s: protocol['issuer_sectors'][cik]
               for cik, symbols in protocol['issuer_members'].items() for s in symbols}
    sectors.update(GEV=sectors['GE'], FDXF=sectors['FDX'], SW=sectors['WRK'])
    sector_paths = {s: [] for s in sorted(set(sectors.values()))}
    stock_exposure, cash_fractions, hhis = {}, [], []
    max_weight = 0.
    for row in account['curve']:
        nav = float(row['equity'])
        weights = {s: float(v) / nav for s, v in row['marked_values'].items()}
        for sector in sector_paths:
            sector_paths[sector].append(sum(w for s, w in weights.items() if sectors[s] == sector))
        for s, w in weights.items():
            stock_exposure[s] = stock_exposure.get(s, 0.) + w / len(account['curve'])
        max_weight = max(max_weight, max(weights.values(), default=0.))
        hhis.append(sum(w * w for w in weights.values()))
        cash_fractions.append(float(row['cash']) / nav)
    return {
        'average_sector_fraction_of_NAV': {s: float(np.mean(v)) for s, v in sector_paths.items()},
        'peak_sector_fraction_of_NAV': {s: max(v) for s, v in sector_paths.items()},
        'five_largest_average_security_exposures': sorted(stock_exposure.items(), key=lambda x: -x[1])[:5],
        'maximum_single_security_fraction_of_NAV': max_weight,
        'mean_security_HHI_on_NAV_weights': float(np.mean(hhis)),
        'average_spendable_cash_fraction_of_NAV': float(np.mean(cash_fractions)),
        'final_receivables_usd': account['curve'][-1]['receivables'],
        'exposure_is_not_return_attribution': True,
    }


def factor_diagnostics():
    decisions = read(HERE / 'formation/decisions.json')
    rows, dependence = [], {}
    for date, row in sorted(decisions.items()):
        common = row['common_eligible']
        correlations = {}
        for left, right in combinations(['S', 'H', 'C'], 2):
            x = [float(Fraction(row['ranks'][left][cik])) for cik in common]
            y = [float(Fraction(row['ranks'][right][cik])) for cik in common]
            rho = float(np.corrcoef(x, y)[0, 1])
            assert np.isfinite(rho)
            key = left + '_' + right
            correlations[key] = rho
            dependence.setdefault(key, []).append(rho)
        rows.append({'date': date, 'common_issuers': len(common),
                     'rank_score_correlations': correlations,
                     'common_issuers_at_exact_annual_closing_high': sum(
                         row['issuer_states'][cik]['values']['H'] == 1. for cik in common)})
    return {
        'method': 'Pearson correlation of the frozen normalized rank scores; C is sector-ranked, S/H globally ranked. Descriptive dependence, not return prediction.',
        'formation_count': len(rows),
        'common_count_range': [min(r['common_issuers'] for r in rows), max(r['common_issuers'] for r in rows)],
        'pairwise': {k: {'mean': float(np.mean(v)), 'median': float(np.median(v)),
                         'minimum': min(v), 'maximum': max(v)} for k, v in dependence.items()},
        'H_exact_high_tie_count_range': [min(r['common_issuers_at_exact_annual_closing_high'] for r in rows),
                                       max(r['common_issuers_at_exact_annual_closing_high'] for r in rows)],
        'H_tie_interpretation': 'H is bounded by 1 and includes the current close. Equal high values are expected; the frozen average rank and CIK tie-break are unchanged.',
        'dates': rows,
    }


def run():
    assert read(HERE / 'screen_audit/verification.json')['status'].startswith('PASS')
    protocol = read(HERE / 'protocol.json')
    for path in sorted((HERE / 'screen_v1').glob('*__*__*.json')):
        verify_period_metrics(read(path))
    own_controls = {'S': 'S_all_price_known', 'H': 'H_all_price_known', 'C': 'C_all_financial_known'}
    outcomes, sensitivities, all_controls = [], [], []
    for cost in ['normal', 'double']:
        benchmark = read(account_path('SPY_full_monthly', cost))
        bm = benchmark['summary']['metrics']
        for name, spec in protocol['candidates'].items():
            path = account_path(name, cost); account = read(path); summary = account['summary']
            assert summary['status'] == 'COMPLETE_MODELED_SCREEN'
            m = summary['metrics']; controls = {}
            required = set(spec['component_controls'] + ['M12_only_common', 'M12_all_price_known'])
            required.update(own_controls[k] for k in spec['components'])
            for control in sorted(required):
                s = read(account_path(control, cost))['summary']
                controls[control] = {'status': s['status'], 'failure': s['failure'],
                    'return': s['metrics']['total_return'] if s['metrics'] else None,
                    'candidate_beats_control': m['total_return'] > s['metrics']['total_return'] if s['metrics'] else None}
            blocks = {year: m['calendar_returns'][year] > bm['calendar_returns'][year]
                      for year in m['calendar_returns']}
            gates = {'full_return_beats_SPY': m['total_return'] > bm['total_return'],
                'drawdown_not_worse_than_SPY': m['max_drawdown'] <= bm['max_drawdown'],
                'positive_holdout_excess': m['holdout_return'] > bm['holdout_return'],
                'at_least3_calendar_blocks_beat_SPY': sum(blocks.values()) >= 3,
                'beats_available_required_controls': all(x['candidate_beats_control'] for x in controls.values()
                                                        if x['candidate_beats_control'] is not None),
                'all_required_controls_complete': all(x['candidate_beats_control'] is not None for x in controls.values())}
            economic_failure = any(not v for k, v in gates.items() if k != 'all_required_controls_complete')
            status = ('REJECTED_AT_COSTED_RESEARCH_SCREEN' if economic_failure else
                      'SCREEN_PASS_PENDING_NATIVE_VALIDATION' if all(gates.values()) else
                      'INCOMPLETE_REQUIRED_CONTROL_COMPARISON')
            outcomes.append({'candidate': name, 'cost': cost, 'status': status, 'metrics': m, 'SPY_metrics': bm,
                'return_gap_percentage_points': 100 * (m['total_return'] - bm['total_return']),
                'holdout_gap_percentage_points': 100 * (m['holdout_return'] - bm['holdout_return']),
                'calendar_blocks_beaten': sum(blocks.values()), 'gates': gates, 'controls': controls,
                'uncertainty': uncertainty(account, benchmark), 'exposures': exposures(account, protocol),
                'costs': {k: summary[k] for k in ['fees_usd', 'slippage_usd', 'traded_notional_usd', 'fill_count', 'direct_minor_sensitivity_usd']},
                'source_path': str(path), 'source_sha256': sha(path), 'paper_admitted': False,
                'interpretation': 'Complete candidate fails the SPY objective independently of incomplete controls. Realized exposure differs; neither lower drawdown nor rank complementarity establishes alpha.'})
            stress = read(account_path(name, cost, 'unresolved_cash_zero'))
            assert stress['summary']['full_window']
            delta = float(account['curve'][-1]['equity']) - float(stress['curve'][-1]['equity'])
            sensitivities.append({'candidate': name, 'cost': cost,
                'standard_total_return': m['total_return'], 'zero_stress_total_return': stress['summary']['metrics']['total_return'],
                'final_NAV_difference_usd': delta, 'return_difference_percentage_points': delta / 1000,
                'maximum_daily_NAV_difference_usd': max(abs(float(a['equity']) - float(b['equity']))
                    for a, b in zip(account['curve'], stress['curve'])),
                'both_below_SPY': max(m['total_return'], stress['summary']['metrics']['total_return']) < bm['total_return'],
                'model_difference_not_a_bound_on_all_possible_delivery_and_reinvestment_paths': True})
        all_controls.extend(read(account_path(name, cost))['summary'] for name in protocol['controls'])
    status = ('ALL_THREE_COMBINATIONS_REJECTED_IN_BOTH_COST_CASES'
              if all(o['status'].startswith('REJECTED') for o in outcomes) else 'REVIEW_COMPLETE_ACCOUNTS')
    save(HERE / 'evaluation.json', {'status': status, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'code_sha256': sha(__file__),
        'outcomes': outcomes, 'sensitivity': sensitivities, 'controls': all_controls,
        'factor_diagnostics': factor_diagnostics(),
        'SPY_matched_target_gross_note': 'All candidates target100% here, so this matches full SPY; it does not match realized candidate exposure or identify stock-selection alpha.',
        'scope': 'Retrospective whole-share modeled screen; not pristine independent OOS, native corporate-action parity, paper admission or live profit.',
        'orders_enabled': False})
    print({'status': status, 'candidate_cost_cases': len(outcomes),
           'normal_cost_returns': {o['candidate']: o['metrics']['total_return'] for o in outcomes if o['cost'] == 'normal'}})


if __name__ == '__main__':
    run()
