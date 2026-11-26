"""Explanatory paired account uncertainty after observing the primary results.

Not a newly preregistered gate, whole-search correction or independent OOS.
Fixed six-month paired blocks follow the earlier native validation method;
all main candidates are included rather than selecting favorable comparisons.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha
sys.path.insert(0, str(ROOT / 'agent'))
from backtest.validation import paired_block_bootstrap


def monthly(row):
    path = Path(row['run_dir']) / 'artifacts/equity.csv'
    f = pd.read_csv(path, index_col=0, parse_dates=True)
    endpoints = f.equity.groupby(f.index.to_period('M')).last()
    values = np.r_[10000. if row['market'] == 'US' else 100000., endpoints.to_numpy()]
    returns = pd.Series(values[1:] / values[:-1] - 1, index=endpoints.index)
    annualization = len(returns) * 365.25 / (f.index[-1] - f.index[0]).days
    return returns, annualization, path


def main():
    rows = read(HERE / 'results.json')['accounts']; out = HERE / 'runtime/uncertainty_v1'; out.mkdir(exist_ok=False)
    receipts, hashes = [], {}
    for market in ['US', 'HK']:
        for policy in ['day2', 'day3']:
            for cost in ['standard', 'stress']:
                candidate = next(r for r in rows if r['market'] == market and r['policy'] == policy and r['cost'] == cost and r['claim'] == 'zero')
                for base in ['momentum', 'benchmark']:
                    benchmark = next(r for r in rows if r['market'] == market and r['policy'] == base and r['cost'] == cost and r['claim'] == 'zero')
                    a, annualization, pa = monthly(candidate); b, other, pb = monthly(benchmark)
                    assert a.index.equals(b.index) and annualization == other
                    result = paired_block_bootstrap(a, b, block_length=6, n_bootstrap=100000,
                        annualization=annualization, confidence=.95, seed=20261111, family_sizes=(1, 32))
                    assert abs(result['cagr_spread'] - (candidate['calendar_cagr'] - benchmark['calendar_cagr'])) < 1e-12
                    hashes.update({str(pa): sha(pa), str(pb): sha(pb)})
                    key = f'{market}_{policy}_{cost}_{base}'
                    pd.DataFrame({'candidate': a, 'benchmark': b}).to_csv(out / f'{key}.csv')
                    receipts.append({'market': market, 'policy': policy, 'cost': cost, 'claim': 'zero', 'benchmark': base, 'result': result})
    for p in [Path(__file__), ROOT / 'agent/backtest/paired_validation.py', ROOT / 'agent/backtest/validation.py', HERE / 'results.json']:
        hashes[str(p)] = sha(p)
    save(HERE / 'uncertainty.json', {'role': 'Explanatory post-result qualification only, not a changed primary gate',
        'method': 'Paired circular6-month blocks,100000 draws,95% nominal intervals;32 possible local candidate/cost/claim/control comparisons for conservative family sensitivity',
        'claims': 'Zero main scenario only; USday3 gross differences retained separately in account results, not asserted statistically validated',
        'complete_historical_search_corrected': False, 'independent_oos': False, 'results': receipts, 'files': hashes})
    print('EXPLANATORY_UNCERTAINTY', len(receipts), 'comparisons', flush=True)


if __name__ == '__main__': main()
