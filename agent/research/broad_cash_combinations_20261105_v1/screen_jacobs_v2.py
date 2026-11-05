"""Costed whole-share screening, kept separate from native/paper execution.

The native buy allocator and US settlement calendar are reused. This simple
accounting path is independently inspectable; it does not claim native parity.
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from functools import lru_cache
from pathlib import Path
import math
import numpy as np
import pandas as pd
from .register import HERE, read, save, sha
from ..cross_market_promotion_20261104.validation_accounts import affordable_buys, fee
from ..us_factor_promotion_20261104.historical_execution import calendar, settlement

D = Decimal


def split_pending(orders, positions, symbol, ratio):
    if ratio < 2 or ratio != int(ratio):
        raise ValueError('Screen supports only integer forward share splits')
    positions[symbol] *= int(ratio)
    for order in orders:
        if order['symbol'] == symbol:
            order['quantity'] *= int(ratio)


def valid(row, trade=False):
    return bool(row) and all(math.isfinite(float(row[k])) and float(row[k]) > 0 for k in ['open', 'high', 'low', 'close']) and (not trade or float(row['volume']) > 0)


@lru_cache(maxsize=1)
def load():
    policy = read(HERE / 'screen_policy.json')
    for path, digest in policy['sources'].items():
        assert sha(path) == digest, path
    data = HERE.parent / 'broad_price_units_20261105_v1'
    req = read(HERE / 'execution_requirements.json')
    symbols = req['security_union']
    quotes = pd.read_parquet(data / 'nominal_price_candidates.parquet')
    quotes = quotes[quotes.historical_symbol.isin(symbols) & (quotes.date >= '2022-12-30') & (quotes.date <= '2026-09-30')]
    raw = pd.read_parquet(data / 'release_subset.parquet', columns=['date', 'ticker', 'volume'])
    raw['date'] = raw['date'].dt.strftime('%Y-%m-%d')
    volumes = {(r.ticker, r.date): r.volume for r in raw.itertuples()}
    prices = {s: {} for s in symbols}
    for row in quotes.itertuples():
        if row.error is not None:
            continue
        prices[row.historical_symbol][row.date] = {**{k: getattr(row, 'nominal_candidate_' + k) for k in ['open', 'high', 'low', 'close']},
            'volume': str(volumes[(row.package_label, row.date)])}
    etf = read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')
    for s in ['SPY', 'QQQ']:
        prices[s] = {day: r for day, r in etf['prices'][s].items() if '2022-12-30' <= day <= '2026-09-30'}
    adjustments = read(data / 'normalization_plan.json')['adjustment_histories_as_published']
    events = defaultdict(list)
    for e in read(data / 'action_leads.json')['events']:
        if e['role'] != 'ACCOUNT_WINDOW' or e['symbol'] not in symbols:
            continue
        possible = [a for a in adjustments[e['symbol']] if a['date'] == e['date']]
        ratio = D(possible[0]['numerator']) / D(possible[0]['denominator']) if len(possible) == 1 else None
        events[e['date']].append({**e, 'screen_kind': 'SPLIT' if ratio is not None and ratio >= 2 and ratio == int(ratio) else 'UNSUPPORTED_DISTRIBUTION',
            'ratio': ratio, 'source_role': 'PUBLISHED_INTEGER_SPLIT_LEAD'})
    for e in read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events']:
        if e['after_research_cutoff'] or e['symbol'] not in symbols:
            continue
        if e['kind'] in ['HOLDING_COMPANY_SUCCESSION', 'EXISTING_SHARE_TICKER_CHANGE']:
            kind = 'ONE_TO_ONE_CONTINUITY'
        else:
            kind = 'UNSUPPORTED_MATERIAL_LIFECYCLE'
        # A weekend completion is processed before the next regular session.
        cal = calendar()
        dates = cal.index[cal.index >= pd.Timestamp(e['effective_date'])]
        if len(dates):
            events[str(dates[0].date())].append({**e, 'screen_kind': kind})
    dividends = defaultdict(list)
    for s, v in read(HERE / 'dividend_inputs.json')['symbols'].items():
        for row in v['rows']:
            if row.get('pay_date') is None or row['pay_date'] < row['ex_date']:
                raise ValueError('Missing/invalid pay date: ' + s)
            dividends[row['ex_date']].append({'symbol': s, **row})
    gaps = defaultdict(list)
    for g in read(HERE / 'dividend_inputs.json')['differences']:
        if g['issue'] == 'PACKAGE_EVENT_MISSING_PUBLISHER_PAYMENT':
            gaps[g['date']].append(g)
    return prices, events, dividends, gaps


def metrics(curve, initial=100000):
    if not curve:
        return {}
    series = pd.Series([float(x['equity']) for x in curve], index=[x['date'] for x in curve])
    history = np.r_[initial, series.values]
    years = (pd.Timestamp(series.index[-1]) - pd.Timestamp('2022-12-30')).days / 365.25
    holdout_start = series.loc[:'2024-12-31'].iloc[-1] if series.index[-1] > '2024-12-31' else None
    blocks = {}
    for year in range(2023, 2027):
        part = series[[s.startswith(str(year)) for s in series.index]]
        if not len(part):
            continue
        before = series.loc[series.index < part.index[0]]
        base = before.iloc[-1] if len(before) else initial
        blocks[str(year)] = float(part.iloc[-1] / base - 1)
    return {'total_return': float(series.iloc[-1] / initial - 1),
        'cagr': float((series.iloc[-1] / initial) ** (1 / years) - 1),
        'max_drawdown': float(-np.min(history / np.maximum.accumulate(history) - 1)),
        'holdout_return': float(series.iloc[-1] / holdout_start - 1) if holdout_start else None,
        'calendar_returns': blocks, 'average_gross': float(np.mean([float(x['gross']) for x in curve])),
        'peak_gross': max(float(x['gross']) for x in curve), 'final_equity': str(series.iloc[-1])}


def execute(name, cost, prices, actions, dividends, gaps, decisions, cost_policy, jacobs_mode):
    universe = [s for s in prices if any(D(r['allocations'][name]['weights'][s]) for r in decisions.values())]
    positions = dict.fromkeys(universe, 0)
    cash = D(100000)
    receipts, fills, events, curve, sensitivities = [], [], [], [], []
    fees = D(0)
    slip = D(0)
    turnover = D(0)
    orders = []
    jacobs_units = D(0)
    jacobs_cash_paid = D(0)
    jacobs_quotes = read(HERE / 'AMTM_screen_quotes.json')['prices']
    def jacobs_value(day):
        if not jacobs_units or jacobs_mode == 'zero_value_stress':
            return D(0)
        reference = D(jacobs_quotes[day]['close'])
        execution = reference * (1 - D(cost_policy['slippage_bps']) / 10000)
        gross = jacobs_units * execution
        charge = max(D(1), gross * D(cost_policy['fee_bps']) / 10000)
        return max(D(0), gross * D('.7') - charge)
    cal = calendar().loc['2022-12-30':'2026-09-30']
    dates = [str(x.date()) for x in cal.index]
    def settle(day, at_open=False):
        nonlocal cash, receipts
        clock = calendar().loc[pd.Timestamp(day), 'open' if at_open else 'close'].isoformat()
        remaining = []
        for row in receipts:
            due = row['due_at']
            if due is not None and pd.Timestamp(due) <= pd.Timestamp(clock):
                cash += row['amount']
                events.append({'kind': 'cash_payment', 'date': day, **row})
            else:
                remaining.append(row)
        receipts = remaining
    def equity(day):
        values = {}
        for s, qty in positions.items():
            if qty:
                bar = prices[s].get(day)
                if not valid(bar):
                    raise ValueError('Missing held price:' + s + ':' + day)
                values[s] = D(bar['close']) * qty
        securities = sum(values.values(), D(0))
        receivable = sum((r['amount'] for r in receipts), D(0)) + jacobs_value(day)
        return cash + receivable + securities, securities, receivable, values
    def target(day):
        nav = equity(day)[0]
        result = []
        for s in universe:
            w = D(decisions[day]['allocations'][name]['weights'][s])
            if w:
                if not valid(prices[s].get(day)):
                    raise ValueError('Missing target price:' + s + ':' + day)
                qty = int(nav * w / D(prices[s][day]['close']))
            else:
                qty = 0
            delta = qty - positions[s]
            if delta:
                result.append({'symbol': s, 'side': 'buy' if delta > 0 else 'sell', 'quantity': abs(delta), 'decision': day})
        return result
    try:
        orders = target(dates[0])
        for index, day in enumerate(dates[1:], 1):
            settle(day, at_open=True)
            for action in actions.get(day, []):
                s = action['symbol']
                if s not in positions:
                    continue
                relevant = bool(positions[s] or any(o['symbol'] == s for o in orders))
                if not relevant:
                    continue
                if s == 'J' and day == '2025-05-16' and action['screen_kind'] == 'UNSUPPORTED_DISTRIBUTION':
                    jacobs_units = D(positions[s]) * D('.060835')
                    events.append({'kind': 'jacobs_stock_right_estimate', 'date': day,
                        'eligible_J_shares': positions[s], 'gross_AMTM_units': str(jacobs_units),
                        'mode': jacobs_mode, 'not_spendable_before': '2025-05-30'})
                    continue
                if action['screen_kind'] == 'SPLIT':
                    old = positions[s]
                    split_pending(orders, positions, s, action['ratio'])
                    events.append({'kind': 'forward_split', 'date': day, 'symbol': s,
                        'ratio': str(action['ratio']), 'old_quantity': old, 'new_quantity': positions[s]})
                elif action['screen_kind'] == 'ONE_TO_ONE_CONTINUITY':
                    events.append({'kind': 'one_to_one_continuity', 'date': day, 'symbol': s})
                else:
                    raise ValueError('Unresolved material action:' + s + ':' + day + ':' + action['screen_kind'])
            for g in gaps.get(day, []):
                qty = positions.get(g['symbol'], 0)
                if not qty:
                    continue
                if g['symbol'] == 'MKTX' and day == '2024-08-12':
                    sensitivities.append({'date': day, 'symbol': 'MKTX', 'kind': 'EXCLUDED_PACKAGE_ONLY_DUPLICATE',
                        'quantity': qty, 'potential_direct_net_cash_usd': str(D(str(g['package_amount'])) * qty * D('.7'))})
                else:
                    raise ValueError('Unknown held dividend payment:' + g['symbol'] + ':' + day)
            for dividend in dividends.get(day, []):
                s = dividend['symbol']; qty = positions.get(s, 0)
                if not qty:
                    continue
                pay_sessions = calendar().index[calendar().index >= pd.Timestamp(dividend['pay_date'])]
                pay_day = pay_sessions[0]
                # Close+5min availability is processed after session close below.
                due = (calendar().loc[pay_day, 'close'] + pd.Timedelta(minutes=5)).isoformat()
                row = {'kind': 'dividend', 'symbol': s, 'ex_date': day,
                    'amount': D(dividend['amount']) * qty * D('.7'), 'eligible_quantity': qty,
                    'gross_per_share': dividend['amount'], 'due_at': due}
                receipts.append(row); events.append({'kind': 'dividend_entitlement', 'date': day, **row})
            sell, buy = [], []
            for order in sorted(orders, key=lambda x: (x['side'] == 'buy', x['symbol'])):
                s = order['symbol']; bar = prices[s].get(day); previous = prices[s].get(dates[index - 1])
                if not valid(bar, True) or not valid(previous, True):
                    raise ValueError('Invalid execution bar:' + s + ':' + day)
                capacity = int(D(str(previous['volume'])) * D('.001'))
                qty = min(order['quantity'], capacity)
                price = D(bar['open']) * (1 + (1 if order['side'] == 'buy' else -1) * D(cost_policy['slippage_bps']) / 10000)
                candidate = (order, D(qty), price, D(capacity), D(1), {'min_qty': '1', 'min_notional': '0'})
                (buy if order['side'] == 'buy' else sell).append(candidate)
            def fill(candidate, quantity):
                nonlocal cash, fees, slip, turnover
                order, _, price, capacity, _, _ = candidate
                qty = int(quantity)
                if not qty:
                    return
                s = order['symbol']; charge = fee(D(qty), price, cost_policy)
                notional = price * qty
                if order['side'] == 'sell':
                    if qty > positions[s] or charge > cash:
                        raise ValueError('Short or fee borrowing')
                    positions[s] -= qty; cash -= charge
                    receipts.append({'kind': 'sale', 'symbol': s, 'date': day,
                        'amount': notional, 'due_at': settlement('US', day)})
                else:
                    if notional + charge > cash:
                        raise ValueError('Borrowed buying power')
                    positions[s] += qty; cash -= notional + charge
                fees += charge; turnover += notional
                slip += abs(price - D(prices[s][day]['open'])) * qty
                fills.append({**order, 'date': day, 'quantity': qty, 'price': str(price),
                    'reference_open': prices[s][day]['open'], 'fee': str(charge), 'capacity': str(capacity)})
            for candidate in sell:
                fill(candidate, min(candidate[1], positions[candidate[0]['symbol']]))
            for candidate, qty in affordable_buys([c for c in buy if c[1] > 0], cash, cost_policy):
                fill(candidate, qty)
            orders = []  # Precommitted DAY orders expire; no chasing canceled orders.
            settle(day)
            # Model the issuer pay-date close+5min; ordinary dividends can fund
            # only later orders. This never changes same-session opening fills.
            remain = []
            close5 = calendar().loc[pd.Timestamp(day), 'close'] + pd.Timedelta(minutes=5)
            for row in receipts:
                if row['due_at'] and pd.Timestamp(row['due_at']) <= close5:
                    cash += row['amount']; events.append({'kind': 'cash_payment', 'date': day, **row})
                else:
                    remain.append(row)
            receipts = remain
            if day == '2025-05-30' and jacobs_units:
                jacobs_cash_paid = jacobs_value(day)
                cash += jacobs_cash_paid
                events.append({'kind': 'jacobs_modeled_cash_equivalent', 'date': day,
                    'amount': str(jacobs_cash_paid), 'mode': jacobs_mode,
                    'gross_AMTM_units': str(jacobs_units), 'broker_sale_or_payment_verified': False})
                jacobs_units = D(0)
            nav, security_value, receivable, values = equity(day)
            if cash < 0 or any(q < 0 for q in positions.values()):
                raise ValueError('Negative balance')
            curve.append({'date': day, 'equity': str(nav), 'cash': str(cash), 'receivables': str(receivable),
                'security_value': str(security_value), 'gross': str(security_value / nav),
                'positions': {s: q for s, q in positions.items() if q},
                'marked_values': {s: str(v) for s, v in values.items()}})
            if day in decisions:
                orders = target(day)
        status, failure = 'COMPLETE_MODELED_SCREEN', None
    except ValueError as error:
        status, failure = 'INCOMPLETE_MATERIAL_INPUT_OR_ACTION', str(error)
    summary = {'strategy': name, 'cost': cost, 'status': status, 'failure': failure,
        'full_window': len(curve) == len(dates) - 1, 'session_count': len(curve),
        'last_complete_session': curve[-1]['date'] if curve else None,
        'metrics': metrics(curve) if status == 'COMPLETE_MODELED_SCREEN' else None,
        'fees_usd': str(fees), 'slippage_usd': str(slip), 'traded_notional_usd': str(turnover),
        'fill_count': len(fills), 'direct_minor_sensitivity_usd': str(sum((D(x['potential_direct_net_cash_usd']) for x in sensitivities), D(0))),
        'native_parity_verified': False, 'paper_admitted': False, 'orders_enabled': False,
        'jacobs_mode': jacobs_mode, 'jacobs_modeled_cash_paid': str(jacobs_cash_paid),
        'corporate_action_is_a_small_value_research_approximation': True}
    return {'summary': summary, 'curve': curve, 'fills': fills, 'events': events, 'sensitivities': sensitivities}



def run():
    out = HERE / 'screen_jacobs_v2'
    out.mkdir(exist_ok=False)
    save(out / 'implementation_seal.json', {
        'started_at_utc': datetime.now(timezone.utc).isoformat(), 'code_sha256': sha(__file__),
        'amendment_sha256': sha(HERE / 'jacobs_screen_amendment.json'),
        'quotes_sha256': sha(HERE / 'AMTM_screen_quotes.json'),
        'original_screen_sha256': sha(HERE / 'screen.py'), 'orders_enabled': False})
    prices, actions, dividends, gaps = load()
    decisions = read(HERE / 'formation_v2/decisions.json')
    summaries = []
    from ..cross_market_promotion_20261104.paper_ledger import plain
    for cost, cost_spec in read(HERE / 'protocol.json')['costs'].items():
        for mode in ['zero_value_stress', 'cash_equivalent_model']:
            with localcontext() as context:
                context.prec = 40
                result = execute('cash_after_capex_investment', cost, prices, actions, dividends, gaps,
                    decisions, {**cost_spec, 'minimum_fee': '1'}, mode)
            original = read(HERE / 'screen_v1' / (cost + '__cash_after_capex_investment.json'))
            assert result['curve'][:len(original['curve'])] == original['curve']
            result['summary']['prefix_before_source_repair_identical'] = True
            save(out / (cost + '__' + mode + '.json'), plain(result))
            summaries.append(result['summary'])
            print(result['summary'], flush=True)
    save(out / 'summary.json', {'status': 'FIXED_SMALL_RIGHT_SENSITIVITY_SCREEN',
        'accounts': summaries, 'orders_enabled': False})


if __name__ == '__main__':
    run()
