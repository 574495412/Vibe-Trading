"""Independent cash/share reconciliation plus existing native benchmark parity.

Does not import the screening engine or its metric/settlement functions.
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path
import hashlib
import json
import exchange_calendars as xcals
from pandas.tseries.holiday import USFederalHolidayCalendar
import pandas as pd

HERE = Path(__file__).resolve().parent
D = Decimal


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)


def run():
    out = HERE / 'screen_jacobs_v2'
    seal = read(out / 'implementation_seal.json')
    assert sha(HERE / 'screen_jacobs_v2.py') == seal['code_sha256']
    assert sha(HERE / 'jacobs_screen_amendment.json') == seal['amendment_sha256']
    assert sha(HERE / 'AMTM_screen_quotes.json') == seal['quotes_sha256']
    child_prices = read(HERE / 'AMTM_screen_quotes.json')['prices']
    dividend_inputs = read(HERE / 'dividend_inputs.json')['symbols']
    splits = read(HERE.parent / 'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    raw = pd.read_parquet(HERE.parent / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet')
    raw = raw[(raw.date >= '2022-12-30') & (raw.date <= '2026-09-30')]
    close = {(r.historical_symbol, r.date): D(r.nominal_candidate_close) for r in raw.itertuples() if r.error is None}
    opening = {(r.historical_symbol, r.date): D(r.nominal_candidate_open) for r in raw.itertuples() if r.error is None}
    etfs = read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')['prices']
    for s in ['SPY', 'QQQ']:
        for date, row in etfs[s].items():
            close[s, date], opening[s, date] = D(row['close']), D(row['open'])
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2028-01-01').schedule
    federal = set(USFederalHolidayCalendar().holidays(start='2022-01-01', end='2028-01-01'))
    due = {}
    for date in cal.loc['2022-12-30':'2026-09-30'].index:
        future = [x for x in cal.index[cal.index > date][:8] if x not in federal]
        due[str(date.date())] = cal.loc[future[1 if date < pd.Timestamp('2024-05-28') else 0], 'close']
    journal_dir = HERE / 'screen_jacobs_audit'
    journal_dir.mkdir(exist_ok=False)
    totals, benchmarks = [], []
    for path in sorted(out.glob('*__*.json')):
        account = read(path)
        summary = account['summary']
        rows = account['curve']
        cash, fee_total = D(100000), D(0)
        child_units, modeled_payment = D(0), D(0)
        positions = defaultdict(int)
        receivables, journal = [], []
        fills = defaultdict(list)
        for fill in account['fills']:
            fills[fill['date']].append(fill)
        cash_rate = D('.006' if summary['cost'] == 'double' else '.003')
        slip_rate = D('.002' if summary['cost'] == 'double' else '.001')
        native_key = 'base' if summary['cost'] == 'normal' else 'double'
        max_difference = D(0)
        for row in rows:
            day = row['date']; session = pd.Timestamp(day)
            opened, end = cal.loc[session, 'open'], cal.loc[session, 'close'] + pd.Timedelta(minutes=5)
            # Settle receipts already available by this opening.
            remaining = []
            for rec in receivables:
                if rec['due'] <= opened:
                    cash += rec['amount']
                    journal.append({'kind': 'payment', 'date': day, 'receipt': rec['key'], 'amount': str(rec['amount'])})
                else:
                    remaining.append(rec)
            receivables = remaining
            for s in list(positions):
                for a in splits.get(s, []):
                    if a['date'] != day:
                        continue
                    ratio = D(a['numerator']) / D(a['denominator'])
                    if positions[s] and ratio >= 2 and ratio == int(ratio):
                        before = positions[s]; positions[s] *= int(ratio)
                        journal.append({'kind': 'split', 'date': day, 'symbol': s, 'before': before, 'after': positions[s], 'ratio': str(ratio)})
            if day == '2025-05-16':
                child_units = D(positions.get('J', 0)) * D('0.060835')
                journal.append({'kind': 'small_stock_right', 'date': day, 'units': str(child_units)})
            for s in list(positions):
                for dividend in dividend_inputs[s]['rows']:
                    if dividend['ex_date'] != day or not positions[s]:
                        continue
                    payment_session = cal.index[cal.index >= pd.Timestamp(dividend['pay_date'])][0]
                    amount = D(dividend['amount']) * D('.7') * positions[s]
                    key = 'dividend:' + s + ':' + day
                    receivables.append({'key': key, 'due': cal.loc[payment_session, 'close'] + pd.Timedelta(minutes=5), 'amount': amount})
                    journal.append({'kind': 'dividend_entitlement', 'date': day, 'symbol': s, 'eligible_quantity': positions[s],
                        'gross_per_share': dividend['amount'], 'net_amount': str(amount), 'receipt': key})
            for idx, fill in enumerate(fills[day]):
                symbol, qty = fill['symbol'], fill['quantity']
                assert qty > 0 and qty == int(qty) and D(qty) <= D(fill['capacity'])
                price = opening[symbol, day] * (1 + (1 if fill['side'] == 'buy' else -1) * slip_rate)
                assert price == D(fill['price'])
                fee = max(D(1), price * qty * cash_rate)
                assert fee == D(fill['fee'])
                fee_total += fee
                if fill['side'] == 'buy':
                    cash -= price * qty + fee
                    positions[symbol] += qty
                else:
                    positions[symbol] -= qty
                    cash -= fee
                    receivables.append({'key': 'sale:' + day + ':' + str(idx), 'amount': price * qty, 'due': due[day]})
                assert cash >= 0 and positions[symbol] >= 0
                journal.append({'kind': 'fill', **fill})
            remaining = []
            for rec in receivables:
                if rec['due'] <= end:
                    cash += rec['amount']
                    journal.append({'kind': 'payment', 'date': day, 'receipt': rec['key'], 'amount': str(rec['amount'])})
                else:
                    remaining.append(rec)
            receivables = remaining
            actual_positions = {s: q for s, q in positions.items() if q}
            assert actual_positions == row['positions'], (path.name, day, 'positions')
            marked = {s: close[s, day] * q for s, q in actual_positions.items()}
            assert marked == {s: D(v) for s, v in row['marked_values'].items()}
            security = sum(marked.values(), D(0)); outstanding = sum((x['amount'] for x in receivables), D(0))
            modeled_right = D(0)
            if child_units and summary['jacobs_mode'] == 'cash_equivalent_model':
                value = D(child_prices[day]['close']) * (1 - slip_rate) * child_units
                modeled_right = max(D(0), value * D('.7') - max(D(1), value * cash_rate))
            if day == '2025-05-30' and child_units:
                modeled_payment = modeled_right
                cash += modeled_payment
                child_units = D(0)
                modeled_right = D(0)
                journal.append({'kind': 'modeled_small_right_payment', 'date': day, 'cash': str(modeled_payment)})
            outstanding += modeled_right
            equity = cash + security + outstanding
            for key, value in [('cash', cash), ('receivables', outstanding), ('security_value', security), ('equity', equity)]:
                difference = abs(D(row[key]) - value)
                max_difference = max(max_difference, difference)
                assert difference < D('1e-20'), (path.name, day, key, difference)
        assert fee_total == D(summary['fees_usd'])
        assert modeled_payment == D(summary['jacobs_modeled_cash_paid'])
        if summary['status'] == 'COMPLETE_MODELED_SCREEN':
            navs = [D(100000)] + [D(r['equity']) for r in rows]
            peak, dd = navs[0], D(0)
            for nav in navs:
                peak = max(peak, nav); dd = max(dd, 1 - nav / peak)
            assert abs(float(navs[-1] / navs[0] - 1) - summary['metrics']['total_return']) < 1e-12
            assert abs(float(dd) - summary['metrics']['max_drawdown']) < 1e-12
        if summary['strategy'] in ['SPY_full_monthly', 'QQQ_full_monthly']:
            folder = 'execution_qqq_repair_v2' if summary['strategy'].startswith('QQQ') else 'execution'
            prior = HERE.parent / 'financial_factor_expansion_20261105_v1' / folder / (native_key + '__' + summary['strategy'].lower()) / 'daily_curve.json'
            native = read(prior)
            assert len(native) == len(rows) == 939
            deviations = [abs(D(a['nav']) - D(b['equity'])) for a, b in zip(native, rows)]
            assert max(deviations) < D('1e-8'), (path.name, max(deviations))
            benchmarks.append({'account': path.stem, 'native_source': str(prior), 'native_source_sha256': sha(prior),
                'sessions': len(rows), 'maximum_nav_difference_usd': str(max(deviations)), 'scope': 'Benchmark_path_only_not_corporate_action_engine_parity'})
        write(journal_dir / (path.stem + '_journal.json'), journal)
        totals.append({'account': path.stem, 'source_sha256': sha(path), 'sessions_checked': len(rows),
            'fills_checked': len(account['fills']), 'journal_events': len(journal), 'max_cash_or_nav_difference_usd': str(max_difference)})
    result = {'status': 'PASS_INDEPENDENT_SMALL_RIGHT_SCREEN_ACCOUNT_ARITHMETIC',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'verification_code_sha256': sha(__file__),
        'accounts': totals, 'benchmark_parity': benchmarks,
        'small_right_scope': 'Independent reconciliation of the stated approximation and zero-value stress, not evidence of actual broker payment or tax treatment.',
        'source_quality_or_native_corporate_action_parity_claimed': False, 'orders_enabled': False}
    write(journal_dir / 'verification.json', result)
    print({'status': result['status'], 'accounts': len(totals),
        'daily_states': sum(x['sessions_checked'] for x in totals), 'fills': sum(x['fills_checked'] for x in totals),
        'native_benchmark_paths': len(benchmarks)})


if __name__ == '__main__':
    with localcontext() as context:
        context.prec = 40
        run()
