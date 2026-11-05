"""Parse source dividend histories; no returns and no missing-to-zero conversion."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import copy
import re
import pandas as pd
from .register import HERE, TREND, read, save, sha


def iso(value, fmt):
    try:
        return datetime.strptime(value.strip(), fmt).date().isoformat()
    except ValueError:
        return None


def run():
    req = read(HERE / 'execution_requirements.json')
    adjustments = read(HERE.parent / 'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    web = {}
    for path in sorted((HERE / 'stockanalysis_web').glob('batch_*.json')):
        batch = read(path)
        parts = batch['result'].split('--------------------------------------------------------------------------------')
        assert len(parts) == len(batch['symbols'])
        for symbol, text in zip(batch['symbols'], parts):
            rows = []
            for line in text.splitlines():
                m = re.match(r'L\d+: ([A-Z][a-z]{2} \d{1,2}, \d{4})\s*\|\s*\$([\d.,]+)\s*\|\s*([^|]+)\|\s*([^|]+)', line)
                if not m:
                    continue
                ex, amount, record, pay = m.groups()
                day = iso(ex, '%b %d, %Y')
                if not '2022-12-30' < day <= '2026-09-30':
                    continue
                # This publisher explicitly says cash amounts are split adjusted.
                # Only integer forward-split leads are provisionally used here.
                # Fractional/non-share price events never scale cash distributions.
                ratio = Decimal(1)
                relevant = []
                for e in adjustments.get(symbol, []):
                    factor = Decimal(e['numerator']) / Decimal(e['denominator'])
                    if day < e['date'] <= '2026-11-04' and factor >= 2 and factor == int(factor):
                        ratio *= factor
                        relevant.append(e)
                rows.append({'ex_date': day, 'amount': str(Decimal(amount.replace(',', '')) * ratio),
                    'source_amount': amount, 'split_unit_multiplier': str(ratio),
                    'unit_basis': 'PUBLISHER_SPLIT_ADJUSTED_RESTORED_USING_INTEGER_FORWARD_SPLIT_LEADS',
                    'unit_adjustment_leads': relevant,
                    'record_date': iso(record, '%b %d, %Y'), 'pay_date': iso(pay, '%b %d, %Y'),
                    'source': 'StockAnalysis publisher table via web extraction',
                    'source_path': str(path), 'source_sha256': sha(path), 'source_line': line,
                    'source_title': text.splitlines()[0], 'primary_issuer_confirmation': False})
            web[symbol] = {'rows': rows, 'source_title': text.splitlines()[0],
                'source_path': str(path), 'source_sha256': sha(path), 'table_found': bool(rows)}
    previous = read(TREND / 'dividend_inputs_screen.json')
    results = copy.deepcopy(previous['symbols'])
    new_symbols = sorted(set(req['security_union']) - set(results))
    for symbol in new_symbols:
        source = HERE / 'nasdaq_capture' / (symbol + '_dividends.json')
        response = read(source)
        records = (((response.get('data') or {}).get('dividends') or {}).get('rows'))
        rows = []
        noncash_or_unreviewed = []
        if records:
            for r in records:
                day = iso(r['exOrEffDate'], '%m/%d/%Y')
                if not day or not '2022-12-30' < day <= '2026-09-30':
                    continue
                if r.get('currency') not in (None, 'USD') or r['type'] != 'Cash':
                    noncash_or_unreviewed.append(r)
                    continue
                rows.append({'ex_date': day, 'amount': str(Decimal(r['amount'].removeprefix('$').replace(',', ''))),
                    'record_date': iso(r['recordDate'], '%m/%d/%Y'), 'pay_date': iso(r['paymentDate'], '%m/%d/%Y'),
                    'declaration_date': iso(r['declarationDate'], '%m/%d/%Y'),
                    'unit_basis': 'NASDAQ_PUBLISHED_AMOUNT_UNSCALED_PENDING_CROSS_CHECK',
                    'source': 'Nasdaq published history', 'source_path': str(source), 'source_sha256': sha(source),
                    'source_row': r, 'primary_issuer_confirmation': False})
        elif symbol in web:
            rows = web[symbol]['rows']
        results[symbol] = {'rows': sorted(rows, key=lambda x: x['ex_date']),
            'noncash_or_unreviewed_rows': noncash_or_unreviewed,
            'no_rows_means': 'SOURCE_UNAVAILABLE_OR_NO_REPORTED_EVENT_NOT_A_PROVEN_ZERO',
            'web_source': web.get(symbol), 'nasdaq_message': response.get('message')}
    etf_path = HERE.parent / 'factor_etf_combinations_20261105_v1/data.json'
    for symbol, distributions in read(etf_path)['dividends'].items():
        if symbol not in ['SPY', 'QQQ']:
            continue
        results[symbol] = {'rows': [{**r, 'source': 'Previously audited ETF distribution input',
            'source_path': str(etf_path), 'source_sha256': sha(etf_path)} for d, r in distributions.items() if '2022-12-30' < d <= '2026-09-30']}
    inventory = read(HERE.parent / 'broad_price_units_20261105_v1/unit_inventory.json')['members']
    raw = pd.read_parquet(HERE.parent / 'broad_price_units_20261105_v1/release_subset.parquet')
    raw = raw[(raw.date > '2022-12-30') & (raw.date <= '2026-09-30') & (raw.dividends > 0)]
    differences = []
    counts = Counter()
    for symbol, item in results.items():
        if symbol in ['SPY', 'QQQ']:
            continue
        expected = {str(r.date.date()): r.dividends for r in raw[raw.ticker == inventory[symbol]['package_label']].itertuples()}
        parsed = {r['ex_date']: r for r in item['rows']}
        if len(parsed) != len(item['rows']):
            # Regular and special components can share an ex-date. Keep their
            # separate published pay dates; reject exact duplicate components.
            keys = [(r['ex_date'], r['pay_date'], r['amount']) for r in item['rows']]
            if len(set(keys)) != len(keys):
                raise ValueError('Duplicate indistinguishable distribution component: ' + symbol)
        for day in sorted(set(expected) | set(parsed)):
            if day not in expected or day not in parsed:
                differences.append({'symbol': symbol, 'date': day,
                    'issue': 'PUBLISHER_ONLY' if day not in expected else 'PACKAGE_EVENT_MISSING_PUBLISHER_PAYMENT',
                    'package_amount': expected.get(day), 'parsed': parsed.get(day)})
            else:
                counts['matching_ex_dates'] += 1
            if day in parsed and parsed[day].get('pay_date') is None and not parsed[day].get('payment_clock_unknown'):
                differences.append({'symbol': symbol, 'date': day, 'issue': 'MISSING_PAYMENT_DATE'})
        item['package_reported_ex_dates'] = expected
        counts['parsed_rows'] += len(item['rows'])
    save(HERE / 'dividend_inputs.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'symbols': results, 'differences': differences,
        'prior_input_sha256': sha(TREND / 'dividend_inputs_screen.json'), 'new_symbols': new_symbols,
        'counts': dict(counts), 'status': 'HISTORICAL_SCREEN_INPUTS_PENDING_MATERIALITY_REVIEW',
        'source_caveat': 'Public current-vintage histories, historical source availability and issuer payment confirmation are not established for every row.',
        'orders_enabled': False})
    print({'symbols': len(results), **counts, 'date_or_payment_differences': len(differences)})
    wanted = set().union(*(set(req['strategies'][n]['symbols_ever_targeted']) for n in read(HERE / 'protocol.json')['candidates']))
    print('candidate differences:', [(d['symbol'], d['date'], d['issue']) for d in differences if d['symbol'] in wanted][:100])


if __name__ == '__main__':
    run()
