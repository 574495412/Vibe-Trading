"""Apply frozen economic screens and quantify small-right sensitivity."""
from datetime import datetime, timezone
import numpy as np
from .register import HERE, read, save, sha


def interval(candidate, benchmark):
    a = np.r_[100000., [float(x['equity']) for x in candidate['curve']]]
    b = np.r_[100000., [float(x['equity']) for x in benchmark['curve']]]
    assert [x['date'] for x in candidate['curve']] == [x['date'] for x in benchmark['curve']]
    differences = np.diff(np.log(a)) - np.diff(np.log(b))
    rng = np.random.default_rng(20261105)
    block = 21
    starts = rng.integers(0, len(differences) - block + 1, size=(2000, int(np.ceil(len(differences) / block))))
    indices = (starts[:, :, None] + np.arange(block)).reshape(2000, -1)[:, :len(differences)]
    samples = differences[indices].mean(axis=1) * 252
    return {'method': '21-session paired overlapping blocks;2000 draws;seed20261105;Bonferroni2 comparisons',
        'annualized_mean_log_relative_growth': float(differences.mean() * 252),
        'familywise95_interval_for_annualized_log_relative_growth': np.quantile(samples, [.0125, .9875]).tolist(),
        'descriptive_not_extra_promotion_gate': True}


def run():
    assert read(HERE / 'screen_audit/verification.json')['status'].startswith('PASS')
    assert read(HERE / 'screen_jacobs_audit/verification.json')['status'].startswith('PASS')
    protocol = read(HERE / 'protocol.json')
    outcomes, sensitivity, comparison = [], [], []
    for cost in ['normal', 'double']:
        benchmark = read(HERE / 'screen_v1' / (cost + '__SPY_full_monthly.json'))
        bm = benchmark['summary']['metrics']
        for name, spec in protocol['candidates'].items():
            path = HERE / ('screen_jacobs_v2/' + cost + '__cash_equivalent_model.json' if name == 'cash_after_capex_investment' else 'screen_v1/' + cost + '__' + name + '.json')
            account = read(path); m = account['summary']['metrics']
            controls = {}
            for control in spec['component_controls'] + ['Q_only_common', 'Q_only_all_known']:
                s = read(HERE / 'screen_v1' / (cost + '__' + control + '.json'))['summary']
                controls[control] = {'status': s['status'], 'failure': s['failure'],
                    'return': s['metrics']['total_return'] if s['metrics'] else None,
                    'candidate_beats_control': m['total_return'] > s['metrics']['total_return'] if s['metrics'] else None}
            blocks = {y: m['calendar_returns'][y] > bm['calendar_returns'][y] for y in m['calendar_returns']}
            gates = {'full_return_beats_SPY': m['total_return'] > bm['total_return'],
                'drawdown_not_worse_than_SPY': m['max_drawdown'] <= bm['max_drawdown'],
                'positive_holdout_excess': m['holdout_return'] > bm['holdout_return'],
                'at_least3_calendar_blocks_beat_SPY': sum(blocks.values()) >= 3,
                'beats_each_available_component_and_quality': all(x['candidate_beats_control'] for x in controls.values() if x['candidate_beats_control'] is not None),
                'all_component_and_quality_controls_complete': all(x['candidate_beats_control'] is not None for x in controls.values())}
            outcomes.append({'candidate': name, 'cost': cost, 'status': 'REJECTED_AT_COSTED_RESEARCH_SCREEN',
                'metrics': m, 'SPY_metrics': bm, 'return_gap_percentage_points': (m['total_return'] - bm['total_return']) * 100,
                'holdout_gap_percentage_points': (m['holdout_return'] - bm['holdout_return']) * 100,
                'calendar_blocks_beaten': sum(blocks.values()), 'gates': gates, 'controls': controls,
                'uncertainty': interval(account, benchmark), 'source_path': str(path), 'source_sha256': sha(path),
                'rejection_basis': 'SPY,holdout and calendar-block failures already decisive; incomplete controls remain unknown and are not classified as failed.',
                'paper_admitted': False})
        model = read(HERE / 'screen_jacobs_v2' / (cost + '__cash_equivalent_model.json'))
        stress = read(HERE / 'screen_jacobs_v2' / (cost + '__zero_value_stress.json'))
        delta = float(model['curve'][-1]['equity']) - float(stress['curve'][-1]['equity'])
        sensitivity.append({'cost': cost, 'gross_AMTM_entitlement': '1.034195',
            'modeled_payment_usd': model['summary']['jacobs_modeled_cash_paid'],
            'final_equity_difference_usd': delta, 'total_return_difference_percentage_points': delta / 1000,
            'max_daily_equity_difference_usd': max(abs(float(a['equity']) - float(b['equity'])) for a, b in zip(model['curve'], stress['curve'])),
            'reject_SPY_in_both_models': model['summary']['metrics']['total_return'] < benchmark['summary']['metrics']['total_return'] and stress['summary']['metrics']['total_return'] < benchmark['summary']['metrics']['total_return'],
            'not_a_mathematical_bound_on_every_possible_reinvestment_path': True})
        for name in ['C_only_common', 'S_only_common', 'F_only_common', 'SPY_full_monthly', 'QQQ_full_monthly']:
            s = read(HERE / 'screen_v1' / (cost + '__' + name + '.json'))['summary']
            comparison.append({'cost': cost, 'strategy': name, **s['metrics']})
    report = {'status': 'BOTH_NEW_COMBINATIONS_REJECTED_IN_BOTH_COST_CASES',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'protocol_sha256': sha(HERE / 'protocol.json'),
        'code_sha256': sha(__file__), 'outcomes': outcomes, 'minor_right_sensitivity': sensitivity,
        'complete_control_comparison': comparison,
        'scope': 'Historical whole-share modeled screen; not forward OOS, full native corporate-action parity, paper admission or live profit.',
        'original_incomplete_attempts_retained': True, 'orders_enabled': False}
    save(HERE / 'evaluation.json', report)
    print({'status': report['status'], 'minor_right_sensitivity': sensitivity})


if __name__ == '__main__':
    run()
