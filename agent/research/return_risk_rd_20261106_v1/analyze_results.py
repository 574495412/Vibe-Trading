"""Independent diagnostic metrics from frozen account NAVs; no optimization."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(folder):
    summary = json.loads((folder / 'summary.json').read_text())
    series, extra = {}, []
    for account in summary['accounts']:
        path = folder / (account['account'] + '.json.gz')
        with gzip.open(path, 'rt') as handle:
            ledger = json.load(handle)
        curve = ledger['curve']
        capital = ledger['initial_cash']
        nav = np.array([capital] + [float(r['nav']) for r in curve])
        daily = nav[1:] / nav[:-1] - 1
        series[account['account']] = daily
        monthly = pd.Series(nav[1:], index=pd.to_datetime([r['date'] for r in curve])).groupby(
            pd.to_datetime([r['date'] for r in curve]).to_period('M')).last().to_numpy()
        monthly_ret = monthly / np.r_[capital, monthly[:-1]] - 1
        peaks = np.maximum.accumulate(nav)
        longest = current = 0
        for v, peak in zip(nav[1:], peaks[1:]):
            current = current + 1 if v < peak else 0
            longest = max(longest, current)
        under_water = int(current)
        close_dates = [r['date'] for r in curve]
        worst_ix = int(np.argmin(nav / peaks))
        old_peaks = np.flatnonzero(nav[:worst_ix + 1] == peaks[worst_ix])
        peak_ix = int(old_peaks[-1])
        recover = np.flatnonzero(nav[worst_ix + 1:] >= peaks[worst_ix])
        recover_ix = int(worst_ix + 1 + recover[0]) if len(recover) and worst_ix else None
        label = lambda i: close_dates[i - 1] if i else 'initial_capital_before_first_session'
        extra.append({'account': account['account'], 'ledger_sha256': digest(path),
            'annualized_daily_volatility_ddof1': float(np.std(daily, ddof=1) * np.sqrt(252)),
            'worst_calendar_month': float(np.min(monthly_ret)),
            'longest_underwater_trading_sessions': longest,
            'underwater_at_end_trading_sessions': under_water,
            'max_drawdown_peak': label(peak_ix), 'max_drawdown_trough': label(worst_ix),
            'max_drawdown_recovered': label(recover_ix) if recover_ix is not None else None,
            'average_settlement_receivables_nav': float(np.mean([
                sum(float(c['amount']) for c in r['receivables'].values() if c['kind'] == 'sale') / float(r['nav']) for r in curve])),
            'average_dividend_receivables_nav': float(np.mean([
                sum(float(c['amount']) for c in r['receivables'].values() if c['kind'] == 'dividend') / float(r['nav']) for r in curve]))})
    rng = np.random.default_rng(20261106)
    uncertainty = []
    for capital in [10000, 100000]:
        for cost in ['standard', 'stress']:
            benchmark = series[f'{capital}__{cost}__SPY_monthly']
            for candidate in ['lean_ema15_30', 'MTUM_vol15_63']:
                returns = series[f'{capital}__{cost}__{candidate}']
                difference = np.log1p(returns) - np.log1p(benchmark)
                n = len(difference)
                starts = rng.integers(0, n - 21 + 1, size=(2000, int(np.ceil(n / 21))))
                indices = (starts[..., None] + np.arange(21)).reshape(2000, -1)[:, :n]
                distribution = difference[indices].mean(axis=1) * 252
                uncertainty.append({'capital_usd': capital, 'cost': cost, 'candidate': candidate,
                    'annualized_mean_log_excess': float(difference.mean() * 252),
                    'two_candidate_bonferroni_two_sided95_interval': np.quantile(distribution, [.0125, .9875]).tolist()})
    return {'kind': 'post_run_diagnostics_no_selection_changes', 'summary_sha256': digest(folder / 'summary.json'),
            'accounts': extra, 'bootstrap': uncertainty,
            'bootstrap_method': '2000 paired moving 21-session blocks; fixed seed 20261106; two candidate Bonferroni two-sided family 95%; annual log difference, not arithmetic CAGR',
            'limitations': ['Already observed history, not new out of sample',
                'Adjustment covers only this two-candidate batch, not all historical research selection',
                'Unrecovered drawdowns are right censored', 'Settlement share is occupancy, not causal opportunity-cost estimate']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.results)
    with args.output.open('x') as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write('\n')
    print(f'Checked {len(result["accounts"])} NAV paths; wrote {args.output}')
