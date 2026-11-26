"""Summarize already audited artifacts and plot native HK accounts."""
import json
from pathlib import Path
import sys
import subprocess
from datetime import datetime, timezone

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    results = read(HERE / 'results.json')
    summary = read(HERE / 'screen_summary.json')
    registry_counts = {'qlib158': 154, 'alpha101': 101}
    sources = read(HERE / 'source_manifest.json')
    assert all(r['status'] == 200 and sha(r['path']) == r['sha256'] for r in sources)
    packt = next(r for r in sources if r['file'].endswith('06_statistical_arbitrage_with_cointegrated_pairs.ipynb'))
    notebook = read(packt['path'])
    cell = ''.join(notebook['cells'][80]['source'])
    assert 'if extra_exits.empty:' in cell and 'continue' in cell
    alpha = next(r for r in sources if r['file'].endswith('03_101_formulaic_alphas.ipynb'))
    alpha_cell = ''.join(read(alpha['path'])['cells'][51]['source'])
    assert 'mul(-.5)' in alpha_cell and '-0.5)' in alpha_cell
    save(HERE / 'source_audit.json', {
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'local_version': '0.1.18', 'upstream_version': '0.1.19',
        'local_git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'upstream_head': next(r['sha'] for r in read(HERE / 'remote_inventory.json') if r['repo'] == 'HKUDS/Vibe-Trading'),
        'registry_counts': registry_counts, 'source_manifest_sha256': sha(HERE / 'source_manifest.json'),
        'directions': {
            'opening_breakout': {'status': 'RULES_AUDITED_DATA_AND_NATIVE_EXECUTION_GAPS',
                'repo': 'alpacahq/Momentum-Trading-Example',
                'rules': {'price_range_usd': [2, 13], 'previous_dollar_volume_proxy_minimum': 500000,
                          'snapshot_gain_percent_minimum': 3.5, 'entry_gain_minimum': .04,
                          'entry_minute_floor_strictly_between': [15, 60], 'opening_range_minutes': 15,
                          'cumulative_share_volume_minimum': 30000, 'macd_pairs': [[12,26],[40,60]],
                          'risk_fraction': .001, 'fallback_stop_multiplier': .95, 'target_R_multiple': 3,
                          'flatten_minutes_before_close': 15},
                'gaps': ['No admitted minute/second history matching original universe',
                         'Cash contract used in this pilot is daily; need native intraday cash/order extension',
                         'Limit-order touch is not a fill; spreads, partial fills, latency and rejected exits require contracts'],
                'license': 'No root license file in pinned repository tree; API license field null; no source copied into strategy'},
            'alpha158': {'status': 'NATIVE_PILOT_COMPLETED_REJECTED_OR_UNKNOWN',
                'formula_checks': ['MA20=Mean(close,20)/close', 'STD20=sample_std(close,20)/close', 'VMA20=Mean(volume,20)/(volume+1e-12)'],
                'local_differences': ['Full-window warmup/missing-data propagation versus upstream min_periods=1',
                                      'Frozen total-return close index and raw share volume',
                                      'Fixed equal-rank/sign portfolio is a local hypothesis, not Qlib learned benchmark'],
                'license_correction': read(HERE / 'license_correction.json')},
            'cointegration': {'status': 'SOURCE_AUDITED_REQUIRES_CAUSAL_AND_NATIVE_SHORT_CONTRACT',
                'source_cell_index_zero_based': 80, 'source_sha256': packt['sha256'],
                'finding': 'get_trades drops entries whose extra period has no exit; selection depends on a later outcome',
                'impact': 'Unclosed exposure must be retained and terminally marked/liquidated; cannot use this exported trade list as causal entry universe',
                'source_method': 'ETF/stock cointegration, two-year formation, Kalman filtering/hedge ratio and half-life z-score; chapter 10 discusses Bayesian rolling hedge ratio',
                'native_gaps': ['Pilot cash account explicitly forbids short holdings', 'Borrow availability, borrow fees/recalls and short dividend obligations', 'Dual-leg partial/rejected fill and unhedged exposure handling']},
            'alpha101': {'status': 'EXISTING_REGISTRY_REUSE_AFTER_SOURCE_FORMULA_AUDIT',
                'source_alpha001_cell_index_zero_based': 51, 'source_sha256': alpha['sha256'],
                'finding': 'Packt alpha001 docstring subtracts 0.5; code multiplies rank by -0.5 and mutates input c. Local alpha101_001 subtracts 0.5.',
                'bounded_future_candidates': ['alpha101_006', 'alpha101_012', 'alpha101_026'],
                'qualification': 'Not added to this frozen pilot; US volume blocked, HK would be an unvalidated universe transfer'},
            'order_book_imbalance': {'status': 'SOURCE_AUDITED_DEFERRED',
                'finding': 'Top-of-book quote-size imbalance (1.8 ratio), one-cent spread/level conditions and 100-share orders; not a full-depth L2 model',
                'gaps': ['No admitted historical quote/trade stream with ordering', 'Native event-order, queue, latency and partial-fill model', 'No root license in pinned repository tree']}
        },
        'native_owners': ['agent/src/skills/factor-research/SKILL.md', 'agent/src/skills/strategy-dev-manager/SKILL.md',
                          'agent/src/factors/registry.py', 'agent/src/tools/factor_analysis_tool.py',
                          'agent/src/tools/autopilot_tool.py', 'agent/src/tools/backtest_tool.py'],
        'local_extensions_used': ['backtest/engines/us_cash_account.py', 'BaseEngine.generate_target_panel',
                                  'Local loader extra feature fields', 'Frozen cohort, eligibility, fees and corporate actions'],
        'feature_publication_clock_status': 'UNVERIFIED: legacy frozen total-return index; final foreign dividend FX and historical event availability not audited; perturbation is computational only',
        'cash_dividend_contract_used': 'legacy',
        'all_sources_fetched': True, 'orders_submitted': 0, 'services_changed': 0,
        'independent_oos': False, 'production_eligible': False
    })
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), sharey=True)
    colors = {'price2': '#b45e21', 'full3': '#006e8a', 'momentum': '#596574'}
    labels = {'price2': 'MA20 + STD20', 'full3': 'MA20 + STD20 + VMA20', 'momentum': '12-1 momentum baseline'}
    for ax, cost in zip(axes, ['standard', 'stress']):
        for policy in ['price2', 'full3', 'momentum']:
            row = next(r for r in results['accounts'] if r['market'] == 'HK' and r['cost'] == cost and r['policy'] == policy)
            equity = pd.read_csv(Path(row['run_dir']) / 'artifacts/equity.csv', index_col=0, parse_dates=True).equity
            ax.plot(equity.index, equity / 100000, label=labels[policy], color=colors[policy], linewidth=1.6)
        ax.axhline(1, color='#999999', linewidth=.8, linestyle='--')
        ax.set_title(cost.capitalize() + ' costs')
        ax.grid(axis='y', alpha=.2)
        ax.tick_params(axis='x', rotation=30)
        ax.spines[['top', 'right']].set_visible(False)
    axes[0].set_ylabel('Net equity / initial HKD 100,000')
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc='lower center', ncol=3, frameon=False, bbox_to_anchor=(.5, .02))
    fig.suptitle('HK daily factor pilot: no candidate passed the frozen gate', fontsize=13)
    fig.text(.5, .105, '2025-08-01 to 2026-09-30 | 10-stock fixed pool | unknown-date cash claims valued at zero', ha='center', fontsize=9)
    fig.tight_layout(rect=(0, .12, 1, .93))
    fig.savefig(HERE / 'hk_native_equity.png', dpi=160)
    plt.close(fig)
    save(HERE / 'execution_history.json', {
        'inputs_v1': 'Aborted at IC check: comparison used in-memory ranks rather than actual serialized tool inputs; no account runs',
        'inputs_v2': 'Diagnostics completed; superseded because license/header-only corrections changed input source hashes',
        'inputs_v3': 'Current immutable input batch; same frozen formulas, signs, portfolio rules and gates',
        'accounts_v1': {'attempted': 10, 'completed_recorded': 8, 'failed_unknown': 2, 'reason': 'WBA CASH_AND_CONTINGENT_RIGHT'},
        'verification_v1': 'Detected vacuous all(empty) paired flag for incomplete US price2; corrected to require two complete matched costs',
        'verification_v2': 'Reverified same native artifacts; no economic result or rule changed',
        'source_downloads': 'Initial timeout and partial notebook timeouts retained in logs; final manifest all fetched and byte-hashed',
        'tests': (HERE / 'tests.log').read_text().strip().splitlines()[-1]
    })
    save(HERE / 'completion.json', {'source_audit_complete': True, 'native_factor_calls': summary['calls'],
        'native_factor_call_errors': len(summary['failures']), 'native_accounts_attempted': 10,
        'complete_native_benches': 8, 'failed_accounts_unknown': 2,
        'all_pilot_candidates_promotable': False, 'independent_oos': False, 'point_in_time_data_certified': False,
        'unsupported_directions_are_not_backtests': True, 'orders_submitted': 0, 'services_changed': 0,
        'source_manifest_sha256': sha(HERE / 'source_manifest.json'), 'results_sha256': sha(HERE / 'results.json')})


if __name__ == '__main__':
    main()
