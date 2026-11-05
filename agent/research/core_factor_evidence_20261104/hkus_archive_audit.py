"""Re-read frozen HK/US ETF study; verify source hashes and stored NAV arithmetic.

This does not rerun a strategy, certify a vendor, or reconstruct every fill.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path('/Users/chrise/GitHub/TradingAgents')
DATA = ROOT / 'data/research/equities_hkus_20261024_v006'
RUN = ROOT / 'results/research/equities_hkus_20261024_v001'
OUTPUT = Path(__file__).resolve().with_name('hkus_archive_audit.json')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    expected = json.loads((RUN / 'source-integrity-audit.json').read_text())['files']
    sources = {name: {'expected': sha, 'actual': digest(DATA / name)} for name, sha in expected.items()}
    if any(x['expected'] != x['actual'] for x in sources.values()):
        raise ValueError('source file hash mismatch')
    summary = json.loads((RUN / 'summary.json').read_text())
    records, curves, max_delta = [], 0, 0.0
    for row in summary['records']:
        source = RUN / row['name'] / 'result.json'
        report = json.loads(source.read_text())
        account = report['account']; metrics = account['metrics']; points = account['equity_curve']
        if not points or points[0]['equity'] <= 0:
            raise ValueError('missing or invalid initial equity')
        if any(a['clock'] >= b['clock'] for a,b in zip(points,points[1:])):
            raise ValueError('unordered or duplicate valuation clocks')
        first, last = points[0]['equity'], points[-1]['equity']
        calc_return = last/first - 1
        high = first; dd = 0.0
        for p in points:
            high = max(high,p['equity'])
            dd = max(dd,1-p['equity']/high)
        err = max(abs(calc_return-metrics['net_return']),abs(dd-metrics['close_max_drawdown']),
                  abs(last-metrics['ending_equity']),abs(row['metrics']['net_return']-metrics['net_return']))
        if err > 1e-7:
            raise ValueError(f"account arithmetic mismatch {row['name']}: {err}")
        max_delta=max(max_delta,err);curves+=len(points)
        records.append({'name':row['name'],'result_sha256':digest(source),'market':row['market'],
                        'phase':row['phase'],'candidate':row['candidate'],'cost_bps_per_side':row['cost_bps'],
                        'initial_equity':first,'final_equity':last,'net_return':calc_return,
                        'max_close_drawdown':dd,'low_price_envelope_drawdown':metrics['max_drawdown'],
                        'closed_trades':metrics['closed_trades'],
                        'dividend_receivables':metrics['dividend_receivables']})
    if len(records)!=108:
        raise ValueError(f'unexpected account count {len(records)}')
    out={'source':'existing historical ETF study; no new strategy runs','source_hashes':sources,
         'source_files_verified':len(sources),'accounts_verified':len(records),'valuation_points':curves,
         'maximum_arithmetic_difference':max_delta,'selection':summary['selection'],
         'cash_and_fill_reconstruction_rerun':False,'broker_verified':False,'live_eligible':False,
         'caveats':['existing 2020-2026 historical sample already inspected',
                    'US: SPY and QQQ; HK: 2800 ETF only, not stock universes',
                    'fixed US 10000 USD and HK 100000 HKD assumptions, not the user 1000U budget',
                    'data and costs not authenticated to broker; unresolved dividend receivables',
                    'sample-outcome diagnostics do not override frozen train selection cash'],
         'accounts':records}
    OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(f"verified {len(sources)} source hashes, {len(records)} accounts, {curves} marks; max error {max_delta:.3g}")


if __name__ == '__main__':
    main()
