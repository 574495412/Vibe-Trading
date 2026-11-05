"""Validate and freeze price/action units before computing strategy returns."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import exchange_calendars as xcals
import pandas as pd

HERE = Path(__file__).resolve().parent
SYMBOLS = ['QUAL', 'MTUM', 'USMV', 'VLUE', 'SPY', 'QQQ']


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, value):
    with Path(p).open('x') as f: json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)


def main():
    issuer = read(HERE/'issuer_data.json'); prices = {}; actions = {}; quality = {}; issues = []
    cal = xcals.get_calendar('XNYS', start='2013-01-01', end='2027-01-31').schedule
    expected = set(str(x.date()) for x in cal.loc['2014-12-31':'2026-09-30'].index)
    for path, expected_sha in issuer['sources'].items():
        assert sha(path) == expected_sha
    for symbol in SYMBOLS:
        raw = read(HERE/'capture'/f'{symbol}_yahoo.json')['chart']
        assert raw['error'] is None and len(raw['result']) == 1
        raw = raw['result'][0]; assert raw['meta']['currency'] == 'USD' and raw['meta']['symbol'] == symbol
        splits = raw.get('events', {}).get('splits', {})
        if splits: issues.append({'symbol': symbol, 'unhandled_splits': splits})
        quotes = raw['indicators']['quote'][0]; dates = [datetime.fromtimestamp(t, timezone.utc).date().isoformat() for t in raw['timestamp']]
        assert len(set(dates)) == len(dates)
        rows = {}; invalid = []
        for i, day in enumerate(dates):
            if day > '2026-09-30': continue
            row = {k: quotes[k][i] for k in ['open', 'high', 'low', 'close', 'volume']}
            valid = all(v is not None and math.isfinite(v) and v > 0 for k,v in row.items() if k != 'volume')
            valid = valid and row['volume'] is not None and math.isfinite(row['volume']) and row['volume'] >= 0
            valid = valid and row['low'] <= min(row['open'],row['close']) <= max(row['open'],row['close']) <= row['high']
            if not valid: invalid.append(day)
            else: rows[day] = {k:str(v) for k,v in row.items()}
        missing = sorted(expected - set(rows)); prices[symbol] = rows
        if missing or invalid: issues.append({'symbol': symbol, 'missing': missing, 'invalid': invalid})
        vendor_divs = {datetime.fromtimestamp(a['date'], timezone.utc).date().isoformat(): a['amount'] for a in raw.get('events', {}).get('dividends', {}).values()}
        divs = {a['ex_date']: a for a in issuer['funds'][symbol]['dividends'] if '2013-01-01' <= a['ex_date'] <= '2026-09-30'}
        assert len(divs) == sum('2013-01-01' <= a['ex_date'] <= '2026-09-30' for a in issuer['funds'][symbol]['dividends'])
        for day, a in divs.items():
            assert float(a['amount']) >= 0 and a['pay_date'] >= day
            if day not in rows and day >= min(rows): issues.append({'symbol':symbol,'dividend_on_missing_price_day':day})
        extra = sorted(k for k in vendor_divs if k <= '2026-09-30' and k not in divs)
        mismatches = {k: {'issuer': a['amount'], 'vendor': vendor_divs[k]} for k,a in divs.items()
                      if k in vendor_divs and abs(float(a['amount'])-vendor_divs[k]) > .000501}
        unresolved = {k:v for k,v in mismatches.items() if not (symbol == 'SPY' and k == '2021-12-17' and v == {'issuer':'1.636431', 'vendor':1.633})}
        if extra or unresolved: issues.append({'symbol':symbol, 'extra_vendor_actions':extra, 'amount_mismatches':unresolved})
        actions[symbol] = divs
        nav = issuer['funds'][symbol].get('issuer_nav', {})
        ratios = [float(row['close']) / float(nav[day]) for day,row in rows.items() if day in nav and float(nav[day]) > 0]
        if ratios and not (.5 < min(ratios) <= max(ratios) < 2):
            issues.append({'symbol':symbol, 'price_nav_scale_ambiguous': [min(ratios),max(ratios)]})
        quality[symbol] = {'first_price':min(rows), 'last_price':max(rows), 'price_rows':len(rows),
            'missing_account_days':missing,'invalid_price_days':invalid,'issuer_distribution_count':len(divs),
            'zero_volume_days':[d for d,r in rows.items() if float(r['volume']) == 0],
            'amount_conflicts_resolved_to_issuer':mismatches,
            'missing_vendor_distributions_restored':{k:a for k,a in divs.items() if k not in vendor_divs},
            'vendor_amount_max_rounding_difference': max([abs(float(a['amount'])-vendor_divs[k]) for k,a in divs.items() if k in vendor_divs] or [0]),
            'price_to_issuer_nav_unit_check': {'count':len(ratios), 'min':min(ratios), 'max':max(ratios)} if ratios else None,
            'splits_reported':splits, 'source_last_date':dates[-1]}
    result = {'status':'PASS_WITH_DECLARED_LIMITS' if not issues else 'FAIL',
        'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'quality':quality, 'issues':issues,
        'split_units':'Captured Yahoo bars end Nov04 at pre-split QUAL227.02/MTUM272.86, issuer NAV227.058194/272.845877. Entire historical close/NAV ratios near1. No 4:1 transformation applied. Nov05 split outside study; frozen bytes only, future downloads need fresh unit check.',
        'dividend_precision':'Use issuer exact distributions, including vendor omissions; Yahoo adjclose ignored.',
        'settlement_correction':'Original protocol shorthand T2/T1 expanded before economic execution: T3 before2017-09-05, T2 before2024-05-28, T1 thereafter. Exchange sessions excluding federal bank holidays; proceeds released at settlement close, following open usable.',
        'payment_clock':'Issuer payable date release at that date close; if not an exchange session, first following close. Modeling assumption, not broker cash evidence.',
        'limitations':['Current source vintage, no historical revisions database','Market bar execution and volume caps are declared model assumptions','No full archive of historical ETF index methodology revisions','Official dates do not prove actual broker receipt times'],
        'sources':{str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and p.suffix not in {'.log','.pyc'} and '__pycache__' not in p.parts},
        'orders_enabled':False, 'independent_oos_verified':False}
    result['corrections_sha256'] = sha(HERE/'data_corrections_v2.json')
    save(HERE/'data_admission_v2.json',result)
    if issues: raise ValueError('Data conflicts retained in data_admission.json')
    save(HERE/'data.json',{'prices':prices,'dividends':actions,'data_admission_sha256':sha(HERE/'data_admission_v2.json')})
    print(json.dumps({'status':result['status'],'sessions':len(expected),'symbols':len(quality),'issues':issues}))


if __name__ == '__main__': main()
