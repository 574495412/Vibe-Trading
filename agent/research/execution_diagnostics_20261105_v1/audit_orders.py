"""Independently reconstruct original targets and the single funded completion."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import pandas as pd
import exchange_calendars as xcals
from pandas.tseries.holiday import USFederalHolidayCalendar
from .register import HERE, TREND, read, save, sha

D = Decimal


def run():
    decisions = read(TREND / 'formation/decisions.json')
    data = HERE.parent / 'broad_price_units_20261105_v1'
    table = pd.read_parquet(data / 'nominal_price_candidates.parquet')
    close = {(r.historical_symbol, r.date): D(r.nominal_candidate_close) for r in table.itertuples() if r.error is None}
    raw = pd.read_parquet(data / 'release_subset.parquet', columns=['date', 'ticker', 'volume'])
    volume_by_package = {(r.ticker, str(r.date.date())): D(str(r.volume)) for r in raw.itertuples()}
    volumes = {(r.historical_symbol, r.date): volume_by_package[r.package_label, r.date] for r in table.itertuples()}
    for symbol, prices in read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')['prices'].items():
        if symbol in ['SPY', 'QQQ']:
            for day, r in prices.items():
                close[symbol, day], volumes[symbol, day] = D(r['close']), D(str(r['volume']))
    split_events = defaultdict(list)
    for symbol, events in read(data / 'normalization_plan.json')['adjustment_histories_as_published'].items():
        for event in events:
            ratio = D(event['numerator']) / D(event['denominator'])
            if ratio >= 2 and ratio == int(ratio):
                split_events[event['date']].append((symbol, ratio))
    split_events['2024-07-11'].append(('WRB', D(3) / 2))
    split_events['2026-01-15'].append(('AMCR', D(1) / 5))
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2028-01-01').schedule
    federal = set(USFederalHolidayCalendar().holidays(start='2022-01-01', end='2028-01-01'))
    def sale_settlement(day):
        date = pd.Timestamp(day)
        future = [x for x in cal.index[cal.index > date][:8] if x not in federal]
        return cal.loc[future[1 if day < '2024-05-28' else 0], 'close']
    totals = []
    for path in sorted((HERE / 'runs').glob('*__*.json')):
        account = read(path); summary = account['summary']
        assert summary['full_window'], (path.name, summary['failure'])
        name, mode = summary['strategy'], summary['execution_mode']
        by_day = {r['date']: r for r in account['curve']}
        fills = defaultdict(list)
        for fill in account['fills']:
            fills[fill['decision']].append(fill)
        scheduled = {e['date']: e for e in account['events'] if e['kind'] == 'completion_scheduled'}
        attempts = {e['date']: e for e in account['events'] if e['kind'] == 'completion_attempt'}
        checked = 0; attempts_checked = 0
        for decision, item in decisions.items():
            if decision == '2022-12-30':
                nav, positions = D(100000), {}
            else:
                row = by_day[decision]; nav, positions = D(row['equity']), row['positions']
            weights = item['allocations'][name]['weights']
            requested = {}
            for symbol, weight in weights.items():
                target = int(nav * D(weight) / close[symbol, decision]) if D(weight) else 0
                delta = target - positions.get(symbol, 0)
                if delta:
                    requested[symbol] = {'side': 'buy' if delta > 0 else 'sell', 'quantity': abs(delta)}
            original_day = str(cal.index[cal.index > pd.Timestamp(decision)][0].date())
            for day in cal.index[(cal.index > pd.Timestamp(decision)) & (cal.index <= pd.Timestamp(original_day))]:
                for symbol, ratio in split_events[str(day.date())]:
                    if symbol in requested:
                        requested[symbol]['quantity'] = int(D(requested[symbol]['quantity']) * ratio)
            cycle_fills = fills[decision]
            by_attempt = defaultdict(list)
            for fill in cycle_fills:
                by_attempt[fill['date']].append(fill)
            def check_day(day, requests, completion):
                nonlocal checked
                seen = set()
                previous = str(cal.index[cal.index < pd.Timestamp(day)][-1].date())
                for fill in by_attempt[day]:
                    symbol = fill['symbol']; assert symbol not in seen
                    seen.add(symbol)
                    assert symbol in requests and fill['side'] == requests[symbol]['side']
                    assert bool(fill.get('completion_attempt')) == completion
                    capacity = int(volumes[symbol, previous] * D('.001'))
                    assert D(fill['capacity']) == capacity
                    assert 0 < fill['quantity'] <= min(capacity, requests[symbol]['quantity'])
                    requests[symbol]['quantity'] -= fill['quantity']
                    checked += 1
            check_day(original_day, requested, False)
            remaining = {s: {'side': 'buy', 'quantity': r['quantity']} for s, r in requested.items() if r['side'] == 'buy' and r['quantity'] > 0}
            if mode == 'day' or not remaining:
                assert all(f['date'] == original_day for f in cycle_fills)
                assert original_day not in scheduled
                continue
            first_sells = [f for f in by_attempt[original_day] if f['side'] == 'sell']
            available = max(sale_settlement(f['date']) for f in first_sells) if first_sells else cal.loc[pd.Timestamp(original_day), 'close']
            retry = str(cal.index[cal['open'] > available][0].date())
            event = scheduled[original_day]
            assert event['execute_date'] == retry
            assert {o['symbol']: {'side': o['side'], 'quantity': o['quantity']} for o in event['original_buy_remainders']} == remaining
            for day in cal.index[(cal.index > pd.Timestamp(original_day)) & (cal.index <= pd.Timestamp(retry))]:
                for symbol, ratio in split_events[str(day.date())]:
                    if symbol in remaining:
                        remaining[symbol]['quantity'] = int(D(remaining[symbol]['quantity']) * ratio)
            attempt = attempts[retry]
            assert {o['symbol']: {'side': o['side'], 'quantity': o['quantity']} for o in attempt['orders']} == remaining
            check_day(retry, remaining, True)
            assert all(f['date'] in [original_day, retry] for f in cycle_fills)
            attempts_checked += 1
        assert checked == len(account['fills'])
        assert attempts_checked == len(attempts) == len(scheduled)
        totals.append({'account': path.stem, 'fills_checked': checked, 'single_completion_attempts_checked': attempts_checked,
            'source_sha256': sha(path)})
    save(HERE / 'order_verification.json', {'status': 'PASS_ORIGINAL_TARGETS_CAPACITY_AND_SINGLE_POST_SETTLEMENT_COMPLETION',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'verification_code_sha256': sha(__file__),
        'accounts': totals, 'engine_imported': False, 'orders_enabled': False})
    print({'accounts': len(totals), 'fills_checked': sum(x['fills_checked'] for x in totals),
        'completion_attempts': sum(x['single_completion_attempts_checked'] for x in totals)})


if __name__ == '__main__':
    with localcontext() as context:
        context.prec = 40
        run()
