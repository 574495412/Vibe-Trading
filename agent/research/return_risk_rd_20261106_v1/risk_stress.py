"""Deterministic, illustrative USD capital / gap / financing stress, no broker I/O."""
import argparse
from decimal import Decimal as D
import json
from pathlib import Path


def scenarios():
    capital = D(10000)
    financing = []
    for fraction in (D(0), D('.5'), D(1)):
        for rate in (D(0), D('.03'), D('.06'), D('.10')):
            financing.append({'debt_fraction_of_initial_capital': str(fraction),
                              'assumed_annual_simple_rate': str(rate),
                              'annual_cost_usd': str(capital * fraction * rate),
                              'initial_nav_cost_fraction': str(fraction * rate)})
    gaps = []
    for label, weights, shocks in [
        ('single_etf_gap', [D(1)], [D('-.2')]),
        ('two_etfs_one_gap', [D('.5'), D('.5')], [D('-.2'), D(0)]),
        ('two_etfs_correlated_gap', [D('.5'), D('.5')], [D('-.2'), D('-.2')]),
        ('twenty_stocks_one_gap', [D('.05')] * 20, [D('-.2')] + [D(0)] * 19),
        ('twenty_stocks_correlated_gap', [D('.05')] * 20, [D('-.2')] * 20),
    ]:
        loss = sum(w * s for w, s in zip(weights, shocks))
        gaps.append({'case': label, 'nav_change': str(loss), 'pnl_usd': str(capital * loss)})
    return {'capital_usd': str(capital), 'kind': 'illustrative_not_backtest_or_forecast',
            'financing': financing, 'overnight_gaps_before_possible_exit': gaps,
            'hkd_collateral_only_fx_haircut': [
                {'assumed_usd_equivalent_collateral': '10000', 'haircut': str(x),
                 'collateral_value_loss_usd': str(capital * x)} for x in (D('.05'), D('.1'))],
            'extra_roundtrip_slippage_fixed_notional': [
                {'per_side_bps': bps, 'roundtrip_cost_usd': str(capital * D(bps) / 10000 * 2)}
                for bps in (10, 50, 100)],
            'limitations': ['No probabilities assigned', 'No broker rates asserted',
                'Fixed debt and notional, not compound daily P&L',
                'Collateral FX loss is separate from USD strategy NAV',
                'No stop can guarantee an exit before the assumed overnight gap']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as handle:
        json.dump(scenarios(), handle, indent=2)
        handle.write('\n')
    print(f'Wrote {args.output}; illustrative stress only')
