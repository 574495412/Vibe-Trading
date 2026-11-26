"""Auxiliary comparison with frozen nominal daily closes; never replaces quotes."""
import numpy as np
import pandas as pd
from common import HERE, read, save, sha

def main():
    base = HERE.parent / 'github_candidates_20261110_v1/runtime/inputs_v3/US/inputs'
    rows = []
    for source in read(HERE / 'acquisition.json')['receipts']:
        f = pd.read_csv(source['path'], index_col=0, parse_dates=True)
        local_dates = f.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None).normalize()
        observed = f.close.groupby(local_dates).last()
        reference = base / (source['symbol'] + '.csv')
        daily = pd.read_csv(reference, index_col=0, parse_dates=True).close
        joined = pd.concat([observed.rename('minute_last_close'), daily.rename('frozen_daily_close')], axis=1, join='inner').dropna()
        error = (joined.minute_last_close / joined.frozen_daily_close - 1).abs()
        rows.append({'symbol': source['symbol'], 'reference': str(reference), 'reference_sha256': sha(reference), 'aligned_sessions': len(joined), 'median_relative_difference': float(error.median()), 'max_relative_difference': float(error.max()), 'sessions_difference_over_1pct': {str(d.date()): float(v) for d, v in error[error > .01].items()}})
    save(HERE / 'daily_close_reconciliation.json', {'rows': rows, 'interpretation': 'Last observed regular minute close versus separate frozen daily close; auction/consolidation/vendor/vintage differences remain possible. Diagnostics only, no price replacement, no unit/vintage certification.', 'account_returns_computed_here': False})
    print('DAILY_REFERENCE', len(rows), 'symbols', sum(r['aligned_sessions'] for r in rows), 'sessions', sum(len(r['sessions_difference_over_1pct']) for r in rows), '>1pct', flush=True)

if __name__ == '__main__':
    main()
