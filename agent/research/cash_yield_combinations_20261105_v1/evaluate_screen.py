"""Evaluate the prospectively fixed return-first contract; unknown stays unknown."""
from datetime import datetime, timezone
import numpy as np
from .register import HERE, read, save, sha
from ..trend_structure_combinations_20261105_v1.evaluate_screen import exposures as prior_exposures, verify_period_metrics


def path(name, cost, case='standard'):
    folder = 'screen_distributions_v3' if name in ['cash_yield_trend_confirmation', 'OCFY_only_common', 'OCFY_all_known'] else 'screen_v1'
    return HERE / folder / (case + '__' + cost + '__' + name + '.json')


def exposures(account, protocol):
    # Sector attribution only: do not represent PHIN as the parent's financial identity.
    import copy
    labeled = copy.deepcopy(protocol)
    for child, parent_symbol in [('PHIN', 'BWA'), ('SOLV', 'MMM'), ('VGNT', 'APTV')]:
        parent = next(c for c, symbols in protocol['issuer_members'].items() if parent_symbol in symbols)
        labeled['issuer_members']['EXPOSURE_LABEL_ONLY_' + child] = [child]
        labeled['issuer_sectors']['EXPOSURE_LABEL_ONLY_' + child] = protocol['issuer_sectors'][parent]
    result = prior_exposures(account, labeled)
    result['distribution_sector_assignment'] = 'PHIN/SOLV/VGNT use parent fixed2022 sector for descriptive attribution only; not shared financial identity.'
    return result


def uncertainty(account, benchmark):
    a = np.r_[100000., [float(r['equity']) for r in account['curve']]]
    b = np.r_[100000., [float(r['equity']) for r in benchmark['curve']]]
    assert [r['date'] for r in account['curve']] == [r['date'] for r in benchmark['curve']]
    differences = np.diff(np.log(a)) - np.diff(np.log(b))
    rng = np.random.default_rng(20261105)
    starts = rng.integers(0, len(differences) - 20, size=(2000, int(np.ceil(len(differences) / 21))))
    indices = (starts[:, :, None] + np.arange(21)).reshape(2000, -1)[:, :len(differences)]
    estimates = differences[indices].mean(axis=1) * 252
    return {'method': 'Paired21session overlapping blocks,2000draws,seed20261105,Bonferroni2;descriptive adaptive-history diagnostic',
        'annualized_mean_log_relative_growth': float(differences.mean() * 252),
        'familywise95_interval': np.quantile(estimates, [0.05 / 4, 1 - 0.05 / 4]).tolist()}


def run():
    assert read(HERE / 'screen_audit/verification.json')['status'].startswith('PASS')
    assert read(HERE / 'screen_distributions_audit/verification.json')['status'].startswith('PASS')
    protocol = read(HERE / 'protocol.json')
    for folder in ['screen_v1', 'screen_phin_v2', 'screen_distributions_v3']:
        for file in (HERE / folder).glob('*__*__*.json'): verify_period_metrics(read(file))
    outcomes, controls, sensitivity = [], [], []
    for cost in ['normal', 'double']:
        benchmark = read(path('SPY_full_monthly', cost)); bm = benchmark['summary']['metrics']
        for name, spec in protocol['candidates'].items():
            account = read(path(name, cost)); s = account['summary']; m = s['metrics']
            if not s['full_window']:
                outcomes.append({'candidate': name, 'cost': cost, 'status': 'INCOMPLETE_CANDIDATE_ACCOUNT',
                    'failure': s['failure'], 'last_complete_session': s['last_complete_session'],
                    'metrics': None, 'paper_admitted': False, 'source_sha256': sha(path(name, cost))})
                continue
            matched = read(path('SPY_gross_' + name, cost))['summary']; assert matched['full_window']
            required = {}
            for control in sorted(set(spec['component_controls'] + spec['own_mask_controls'])):
                cs = read(path(control, cost))['summary']; cm = cs['metrics']
                dominates = (cm['total_return'] >= m['total_return'] and cm['max_drawdown'] <= m['max_drawdown']
                    and (cm['total_return'] > m['total_return'] or cm['max_drawdown'] < m['max_drawdown'])) if cm else None
                required[control] = {'status': cs['status'], 'failure': cs['failure'], 'metrics': cm,
                                     'control_dominates_candidate_return_and_drawdown': dominates}
            gates = {'full_return_beats_SPY': m['total_return'] > bm['total_return'],
                'full_return_beats_target_gross_SPY': m['total_return'] > matched['metrics']['total_return'],
                'positive_historical_holdout_excess': m['holdout_return'] > bm['holdout_return'],
                'maximum_drawdown_within35percent': m['max_drawdown'] <= .35,
                'no_known_required_control_dominates': not any(c['control_dominates_candidate_return_and_drawdown'] is True for c in required.values()),
                'all_required_controls_complete': all(c['metrics'] is not None for c in required.values())}
            known_failure = any(not v for k, v in gates.items() if k != 'all_required_controls_complete')
            status = 'REJECTED_AT_COSTED_RESEARCH_SCREEN' if known_failure else (
                'SCREEN_PASS_PENDING_EXECUTION_AND_EXPOSURE_VALIDATION' if all(gates.values()) else 'INCOMPLETE_REQUIRED_CONTROL_COMPARISON')
            outcomes.append({'candidate': name, 'cost': cost, 'status': status, 'metrics': m, 'SPY_metrics': bm,
                'target_gross_SPY_metrics': matched['metrics'], 'gates': gates, 'required_controls': required,
                'full_return_gap_percentage_points': 100 * (m['total_return'] - bm['total_return']),
                'holdout_gap_percentage_points': 100 * (m['holdout_return'] - bm['holdout_return']),
                'calendar_blocks_beaten_not_a_gate': sum(m['calendar_returns'][y] > bm['calendar_returns'][y] for y in m['calendar_returns']),
                'uncertainty': uncertainty(account, benchmark), 'exposures': exposures(account, protocol),
                'costs': {k: s[k] for k in ['fees_usd', 'slippage_usd', 'fill_count', 'traded_notional_usd']},
                'source_sha256': sha(path(name, cost)), 'paper_admitted': False})
            stress = read(path(name, cost, 'unresolved_cash_zero'))['summary']
            sensitivity.append({'candidate': name, 'cost': cost, 'status': stress['status'], 'failure': stress['failure'],
                'standard_return': m['total_return'], 'zero_claim_return': stress['metrics']['total_return'] if stress['metrics'] else None,
                'standard_minus_zero_claim_percentage_points': 100 * (m['total_return'] - stress['metrics']['total_return']) if stress['metrics'] else None,
                'zero_claim_full_return_beats_SPY': stress['metrics']['total_return'] > bm['total_return'] if stress['metrics'] else None,
                'not_a_bound_on_all_delivery_and_reinvestment_paths': True})
        controls.extend(read(path(c, cost))['summary'] for c in protocol['controls'])
    candidate_status = {}
    for name in protocol['candidates']:
        cases = [r for r in outcomes if r['candidate'] == name]
        candidate_status[name] = ('REJECTED' if any(r['status'].startswith('REJECTED') for r in cases) else
            'SCREEN_PASS_PENDING_ADDITIONAL_VALIDATION' if all(r['status'].startswith('SCREEN_PASS') for r in cases) else 'INCOMPLETE')
    save(HERE / 'evaluation.json', {'status': 'CASH_YIELD_FIRST_SCREEN_EVALUATED',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_status': candidate_status,
        'outcomes': outcomes, 'controls': controls, 'sensitivity': sensitivity,
        'protocol_sha256': sha(HERE / 'protocol.json'), 'code_sha256': sha(__file__),
        'scope': 'Adaptive retrospective costed model screen with reported-share valuation proxy; not pristine independent OOS, full native execution parity, paper admission or live profit.',
        'old_failure_results_or_gates_rewritten': False, 'orders_enabled': False})
    print({'candidate_status': candidate_status, 'normal_cost_results': [
        {k: r.get(k) for k in ['candidate', 'status', 'metrics', 'failure']} for r in outcomes if r['cost'] == 'normal']})


if __name__ == '__main__': run()
