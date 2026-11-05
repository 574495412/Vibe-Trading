"""Apply the preregistered three-candidate screen; retain unknown controls."""
from datetime import datetime, timezone
import numpy as np
from .register import HERE, read, save, sha


def account_path(name, cost, case='standard'):
    folder = 'screen_spinoff_v2' if name in ['momentum_low_risk', 'M_only_common', 'M_all_known', 'R_only_common'] else 'screen_v1'
    return HERE / folder / (case + '__' + cost + '__' + name + '.json')


def uncertainty(account, benchmark):
    a = np.r_[100000., [float(r['equity']) for r in account['curve']]]
    b = np.r_[100000., [float(r['equity']) for r in benchmark['curve']]]
    assert [r['date'] for r in account['curve']] == [r['date'] for r in benchmark['curve']]
    differences = np.diff(np.log(a)) - np.diff(np.log(b))
    rng = np.random.default_rng(20261105)
    starts = rng.integers(0, len(differences) - 20, size=(2000, int(np.ceil(len(differences) / 21))))
    indices = (starts[:, :, None] + np.arange(21)).reshape(2000, -1)[:, :len(differences)]
    estimates = differences[indices].mean(axis=1) * 252
    return {'method': 'Paired21-session overlapping blocks;2000 draws;seed20261105;Bonferroni3;descriptive only',
        'annualized_mean_log_relative_growth': float(differences.mean() * 252),
        'familywise95_interval': np.quantile(estimates, [0.05 / 6, 1 - 0.05 / 6]).tolist()}


def exposures(account, protocol):
    sectors = {s: protocol['issuer_sectors'][cik] for cik, symbols in protocol['issuer_members'].items() for s in symbols}
    sectors.update(GEV=sectors['GE'], FDXF=sectors['FDX'])
    names = sorted(set(sectors.values()))
    sector_paths = {s: [] for s in names}
    stock_exposure = {}
    max_weight = 0
    hhis, cash_fractions = [], []
    for row in account['curve']:
        nav = float(row['equity']); weights = {s: float(v) / nav for s, v in row['marked_values'].items()}
        for sector in names:
            sector_paths[sector].append(sum(v for s, v in weights.items() if sectors[s] == sector))
        for s, w in weights.items():
            stock_exposure[s] = stock_exposure.get(s, 0) + w / len(account['curve'])
        max_weight = max(max_weight, max(weights.values(), default=0))
        hhis.append(sum(w * w for w in weights.values()))
        cash_fractions.append(float(row['cash']) / nav)
    return {'average_sector_fraction_of_NAV': {s: float(np.mean(v)) for s, v in sector_paths.items()},
        'peak_sector_fraction_of_NAV': {s: max(v) for s, v in sector_paths.items()},
        'five_largest_average_security_exposures': sorted(stock_exposure.items(), key=lambda x: -x[1])[:5],
        'maximum_single_security_fraction_of_NAV': max_weight,
        'mean_security_HHI_on_NAV_weights': float(np.mean(hhis)),
        'average_spendable_cash_fraction_of_NAV': float(np.mean(cash_fractions)),
        'final_receivables_usd': account['curve'][-1]['receivables'],
        'exposure_is_not_return_attribution': True}


def run():
    for file in ['screen_audit/verification.json', 'screen_spinoff_audit/verification.json']:
        assert read(HERE / file)['status'].startswith('PASS')
    protocol = read(HERE / 'protocol.json')
    outcomes, sensitivities, controls_all = [], [], []
    for cost in ['normal', 'double']:
        benchmark = read(account_path('SPY_full_monthly', cost))
        bm = benchmark['summary']['metrics']
        for name, spec in protocol['candidates'].items():
            path = account_path(name, cost); account = read(path); summary = account['summary']
            assert summary['status'] == 'COMPLETE_MODELED_SCREEN'
            m = summary['metrics']; controls = {}
            for control in sorted(set(spec['component_controls'] + ['M_all_known', 'Q_all_known'])):
                s = read(account_path(control, cost))['summary']
                controls[control] = {'status': s['status'], 'failure': s['failure'],
                    'return': s['metrics']['total_return'] if s['metrics'] else None,
                    'candidate_beats_control': m['total_return'] > s['metrics']['total_return'] if s['metrics'] else None}
            blocks = {y: m['calendar_returns'][y] > bm['calendar_returns'][y] for y in m['calendar_returns']}
            gates = {'full_return_beats_SPY': m['total_return'] > bm['total_return'],
                'drawdown_not_worse_than_SPY': m['max_drawdown'] <= bm['max_drawdown'],
                'positive_holdout_excess': m['holdout_return'] > bm['holdout_return'],
                'at_least3_calendar_blocks_beat_SPY': sum(blocks.values()) >= 3,
                'beats_available_components_and_own_mask_controls': all(x['candidate_beats_control'] for x in controls.values() if x['candidate_beats_control'] is not None),
                'all_required_controls_complete': all(x['candidate_beats_control'] is not None for x in controls.values())}
            decisive_failure = not all(gates[k] for k in ['full_return_beats_SPY', 'drawdown_not_worse_than_SPY', 'positive_holdout_excess', 'at_least3_calendar_blocks_beat_SPY'])
            status = 'REJECTED_AT_COSTED_RESEARCH_SCREEN' if decisive_failure else ('SCREEN_PASS_PENDING_NATIVE_VALIDATION' if all(gates.values()) else 'INCOMPLETE_REQUIRED_CONTROL_COMPARISON')
            outcomes.append({'candidate': name, 'cost': cost, 'status': status, 'metrics': m, 'SPY_metrics': bm,
                'return_gap_percentage_points': 100 * (m['total_return'] - bm['total_return']),
                'holdout_gap_percentage_points': 100 * (m['holdout_return'] - bm['holdout_return']),
                'calendar_blocks_beaten': sum(blocks.values()), 'gates': gates, 'controls': controls,
                'uncertainty': uncertainty(account, benchmark), 'exposures': exposures(account, protocol),
                'costs': {k: summary[k] for k in ['fees_usd', 'slippage_usd', 'traded_notional_usd', 'fill_count', 'direct_minor_sensitivity_usd']},
                'source_path': str(path), 'source_sha256': sha(path), 'paper_admitted': False,
                'interpretation': 'SPY failures are decisive for this goal; incomplete component controls remain unknown. Lower realized exposure contributes to lower drawdown; no alpha claim.'})
            stress = read(account_path(name, cost, 'unresolved_cash_zero'))
            assert stress['summary']['status'] == 'COMPLETE_MODELED_SCREEN'
            delta = float(account['curve'][-1]['equity']) - float(stress['curve'][-1]['equity'])
            sensitivities.append({'candidate': name, 'cost': cost,
                'standard_total_return': m['total_return'], 'zero_stress_total_return': stress['summary']['metrics']['total_return'],
                'final_NAV_difference_usd': delta, 'return_difference_percentage_points': delta / 1000,
                'maximum_daily_NAV_difference_usd': max(abs(float(a['equity']) - float(b['equity'])) for a, b in zip(account['curve'], stress['curve'])),
                'both_below_SPY': max(m['total_return'], stress['summary']['metrics']['total_return']) < bm['total_return'],
                'model_difference_not_a_bound_on_all_possible_delivery_and_reinvestment_paths': True})
        for name in protocol['controls']:
            s = read(account_path(name, cost))['summary']
            controls_all.append(s)
    status = 'ALL_THREE_COMBINATIONS_REJECTED_IN_BOTH_COST_CASES' if all(o['status'].startswith('REJECTED') for o in outcomes) else 'REVIEW_COMPLETE_ACCOUNTS'
    report = {'status': status, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'), 'code_sha256': sha(__file__),
        'outcomes': outcomes, 'sensitivity': sensitivities, 'controls': controls_all,
        'scope': 'Retrospective historical whole-share modeled screen; not pristine independent OOS, full native corporate-action parity, paper admission or live profit.',
        'orders_enabled': False}
    save(HERE / 'evaluation.json', report)
    print({'status': status, 'normal_cost_results': [{k: x[k] for k in ['candidate', 'return_gap_percentage_points', 'calendar_blocks_beaten']} for x in outcomes if x['cost'] == 'normal'],
        'sensitivity': sensitivities})


if __name__ == '__main__':
    run()
