# Isolated third-stage adapter; original engine remains unchanged.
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
from agent.research.cash_yield_combinations_20261105_v1.register import HERE, read, save, sha
from agent.research.cross_market_promotion_20261104.validation_accounts import fee
from agent.research.cash_allocator_fix_20261106_v1.allocator import affordable_buys
from agent.research.us_factor_promotion_20261104.historical_execution import calendar, settlement

from agent.research.funding_execution_rd_20261106_v1.rounding import quantities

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
    policy = read(HERE / 'screen_policy_v3.json')
    for path, digest in policy['sources'].items():
        assert sha(path) == digest, path
    amendment = read(HERE / 'distribution_screen_amendment_v3.json')
    for path, digest in amendment['sources'].items():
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
    prices.update(read(HERE / 'distribution_child_quotes_v3.json')['quotes'])
    adjustments = read(data / 'normalization_plan.json')['adjustment_histories_as_published']
    events = defaultdict(list)
    for e in read(data / 'action_leads.json')['events']:
        if e['role'] != 'ACCOUNT_WINDOW' or e['symbol'] not in symbols:
            continue
        possible = [a for a in adjustments[e['symbol']] if a['date'] == e['date']]
        ratio = D(possible[0]['numerator']) / D(possible[0]['denominator']) if len(possible) == 1 else None
        events[e['date']].append({**e, 'screen_kind': 'SPLIT' if ratio is not None and ratio >= 2 and ratio == int(ratio) else 'UNSUPPORTED_DISTRIBUTION',
            'ratio': ratio, 'source_role': 'PUBLISHED_INTEGER_SPLIT_LEAD'})
        if (e['symbol'], e['date']) in [('WRB', '2024-07-11'), ('AMCR', '2026-01-15')]:
            events[e['date']][-1].update(screen_kind='RATIONAL_SHARE_SPLIT',
                ratio=D('1.5' if e['symbol'] == 'WRB' else '.2'), source_role='ISSUER_CONFIRMED_ACTUAL_SHARE_SPLIT')
        for distribution in amendment['events']:
            if (e['symbol'], e['date']) == (distribution['symbol'], distribution['date']):
                events[e['date']][-1].update(screen_kind='MODELED_CHILD_DISTRIBUTION',
                    child=distribution['child'], ratio=D(distribution['ratio']), source_role='ISSUER_DECLARED_STOCK_DISTRIBUTION')
    for e in read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events']:
        if e['after_research_cutoff'] or e['symbol'] not in symbols:
            continue
        if e['kind'] in ['HOLDING_COMPANY_SUCCESSION', 'EXISTING_SHARE_TICKER_CHANGE']:
            kind = 'ONE_TO_ONE_CONTINUITY'
        elif (e['symbol'], e['effective_date']) in [('SEE', '2026-04-09'), ('JNPR', '2025-07-02'), ('ATVI', '2023-10-13')]:
            kind = 'FIXED_GROSS_CASH_MERGER_RECEIVABLE'
        elif e['symbol'] in ['HES', 'CMA']:
            kind = 'MODELED_STOCK_MERGER'
        elif e['symbol'] == 'WRK':
            kind = 'WRK_MIXED_MERGER'
        else:
            kind = 'UNSUPPORTED_MATERIAL_LIFECYCLE'
        # A weekend completion is processed before the next regular session.
        cal = calendar()
        effective_session = '2024-07-08' if e['symbol'] == 'WRK' else e['effective_date']
        dates = cal.index[cal.index >= pd.Timestamp(effective_session)]
        if len(dates):
            events[str(dates[0].date())].append({**e, 'screen_kind': kind})
    suspension = policy['ordinary_exchange_suspension']
    events[suspension['session']].append(suspension)
    dividends = defaultdict(list)
    for s, v in read(HERE / 'dividend_inputs.json')['symbols'].items():
        for row in v['rows']:
            if (row.get('pay_date') is None and not row.get('payment_clock_unknown')) or (row.get('pay_date') is not None and row['pay_date'] < row['ex_date']):
                raise ValueError('Missing/invalid pay date: ' + s)
            dividends[row['ex_date']].append({'symbol': s, **row})
    gaps = defaultdict(list)
    for g in read(HERE / 'dividend_inputs.json')['differences']:
        if g['issue'] == 'PACKAGE_EVENT_MISSING_PUBLISHER_PAYMENT':
            gaps[g['date']].append(g)
    return prices, events, dividends, gaps


def metrics(curve, initial=10000):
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


def execute(name, cost, prices, actions, dividends, gaps, decisions, cost_policy, assumption_case='standard', mode='baseline'):
    if mode not in ['baseline','tracking_rounding','instant_sales_cf','reissue_day_cf','zero_cost_cf','instant_distributions_cf']:
        raise ValueError('Unregistered execution mode')
    if mode == 'zero_cost_cf':
        cost_policy = {'fee_bps':'0','slippage_bps':'0','minimum_fee':'0'}
    targets, execution_audit = [], []
    universe = [s for s in prices if any(D(r['allocations'][name]['weights'].get(s, '0')) for r in decisions.values())]
    positions = dict.fromkeys(universe, 0)
    cash = D(10000)
    receipts, fills, events, curve, sensitivities = [], [], [], [], []
    fees = D(0)
    slip = D(0)
    turnover = D(0)
    orders = []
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
                events.append({**row, 'receipt_kind': row['kind'], 'kind': 'cash_payment', 'date': day})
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
        for rec in receipts:
            if rec['kind'] == 'distribution_asset':
                child = rec['symbol']
                claim_value = D(0) if assumption_case == 'unresolved_cash_zero' else rec['quantity'] * D(prices[child][day]['close'])
                values[child] = values.get(child, D(0)) + claim_value
        securities = sum(values.values(), D(0))
        receivable = sum((r['amount'] for r in receipts if r['kind'] != 'distribution_asset'), D(0))
        return cash + receivable + securities, securities, receivable, values
    def target(day):
        nav = equity(day)[0]
        weights = decisions[day]['allocations'][name]['weights']
        positive = {s: w for s, w in weights.items() if D(w) > 0}
        for s in positive:
            if not valid(prices[s].get(day)):
                raise ValueError('Missing target price:' + s + ':' + day)
        closes = {s: prices[s][day]['close'] for s in positive}
        qtys, trace = quantities(nav, positive, closes,
                                'tracking_rounding' if mode == 'tracking_rounding' else 'baseline')
        targets.append({'date': day, 'nav': str(nav), 'weights': positive,
                        'closes': closes, 'positions_before': dict(positions), **trace})
        result = []
        for s in universe:
            delta = qtys.get(s, 0) - positions[s]
            if delta:
                result.append({'symbol': s, 'side': 'buy' if delta > 0 else 'sell', 'quantity': abs(delta), 'decision': day})
        return result
    try:
        orders = target(dates[0])
        for index, day in enumerate(dates[1:], 1):
            settle(day, at_open=True)
            remaining = []
            for rec in receipts:
                if rec['kind'] == 'distribution_asset' and rec['liquidation_date'] == day:
                    bar = prices[rec['symbol']][day]
                    assert valid(bar, True)
                    price = D(bar['open']) * (1 - D(cost_policy['slippage_bps']) / 10000)
                    qty = rec['quantity']
                    if assumption_case == 'unresolved_cash_zero':
                        proceeds, charge = D(0), D(0)
                    else:
                        charge = fee(qty, price, cost_policy)
                        proceeds = qty * price - charge
                        assert proceeds >= 0
                        fees += charge; turnover += qty * price
                        slip += (D(bar['open']) - price) * qty
                    remaining.append({'kind': 'distribution_cash_proceeds', 'symbol': rec['symbol'],
                        'amount': proceeds, 'due_at': settlement('US', day)})
                    events.append({'kind': 'modeled_child_liquidation', 'date': day, 'symbol': rec['symbol'],
                        'quantity': str(qty), 'modeled_price': str(price), 'fee': str(charge), 'net_proceeds': str(proceeds)})
                else:
                    remaining.append(rec)
            receipts = remaining
            for action in actions.get(day, []):
                s = action['symbol']
                if s not in positions:
                    continue
                relevant = bool(positions[s] or any(o['symbol'] == s for o in orders))
                if not relevant:
                    continue
                if action['screen_kind'] == 'SPLIT':
                    old = positions[s]
                    split_pending(orders, positions, s, action['ratio'])
                    events.append({'kind': 'forward_split', 'date': day, 'symbol': s,
                        'ratio': str(action['ratio']), 'old_quantity': old, 'new_quantity': positions[s]})
                elif action['screen_kind'] == 'MODELED_CHILD_DISTRIBUTION':
                    quantity = D(positions[s]) * action['ratio']
                    if quantity:
                        assert valid(prices[action['child']].get(day))
                        receipts.append({'kind': 'distribution_asset', 'symbol': action['child'], 'parent': s,
                            'quantity': quantity, 'amount': D(0), 'due_at': None, 'liquidation_date': dates[index + 1]})
                        events.append({'kind': 'modeled_child_entitlement', 'date': day, 'parent': s,
                            'symbol': action['child'], 'parent_quantity': positions[s], 'ratio': str(action['ratio']), 'quantity': str(quantity)})
                elif action['screen_kind'] == 'RATIONAL_SHARE_SPLIT':
                    old = positions[s]; exact = D(old) * action['ratio']
                    positions[s] = int(exact); residual = exact - positions[s]
                    for order in orders:
                        if order['symbol'] == s:
                            order['quantity'] = int(D(order['quantity']) * action['ratio'])
                    fraction_value = residual * D(prices[s][day]['open']) * (1 - D(cost_policy['slippage_bps']) / 10000) * (1 - D(cost_policy['fee_bps']) / 10000)
                    if assumption_case == 'unresolved_cash_zero':
                        fraction_value = D(0)
                    due_at = (calendar().loc[pd.Timestamp(day), 'close'] + pd.Timedelta(minutes=5)).isoformat()
                    receipts.append({'kind': 'modeled_fractional_cash', 'symbol': s, 'date': day,
                        'amount': fraction_value, 'due_at': due_at, 'residual_quantity': str(residual)})
                    events.append({'kind': 'rational_share_split', 'date': day, 'symbol': s,
                        'ratio': str(action['ratio']), 'old_quantity': old, 'new_quantity': positions[s],
                        'residual_quantity': str(residual), 'modeled_fractional_cash': str(fraction_value)})
                elif action['screen_kind'] == 'MODELED_STOCK_MERGER':
                    old = positions[s]; positions[s] = 0
                    orders = [o for o in orders if o['symbol'] != s]
                    term = action['consideration']['stock']; child = term['symbol_at_event']
                    ratio = D(term['shares_per_old_share']); quantity = old * ratio
                    if quantity:
                        assert valid(prices[child].get(day))
                        receipts.append({'kind': 'distribution_asset', 'symbol': child, 'parent': s,
                            'quantity': quantity, 'amount': D(0), 'due_at': None, 'liquidation_date': dates[index + 1]})
                    events.append({'kind': 'modeled_stock_merger_entitlement', 'date': day, 'symbol': s,
                        'eligible_quantity': old, 'child': child, 'child_quantity': str(quantity), 'ratio': str(ratio)})
                elif action['screen_kind'] == 'WRK_MIXED_MERGER':
                    old = positions[s]; positions[s] = 0
                    orders = [o for o in orders if o['symbol'] != s]
                    fixed_cash = D(0) if assumption_case == 'unresolved_cash_zero' else D(5) * old
                    receipts.append({'kind': 'cash_merger_gross', 'symbol': s, 'date': day,
                        'amount': fixed_cash, 'due_at': None, 'eligible_quantity': old})
                    if old:
                        receipts.append({'kind': 'distribution_asset', 'symbol': 'SW', 'parent': 'WRK',
                            'quantity': D(old), 'amount': D(0), 'due_at': None, 'liquidation_date': dates[index + 1]})
                    events.append({'kind': 'mixed_merger_entitlement', 'date': day, 'symbol': s,
                        'eligible_quantity': old, 'fixed_cash_receivable': str(fixed_cash), 'child': 'SW', 'child_quantity': old})
                elif action['screen_kind'] == 'FIXED_GROSS_CASH_MERGER_RECEIVABLE':
                    old = positions[s]; positions[s] = 0
                    orders = [o for o in orders if o['symbol'] != s]
                    amount = D(action['consideration']['fixed_cash_usd_per_share']) * old
                    if assumption_case == 'unresolved_cash_zero':
                        amount = D(0)
                    receipts.append({'kind': 'cash_merger_gross', 'symbol': s, 'date': day,
                        'amount': amount, 'due_at': None, 'eligible_quantity': old})
                    events.append({'kind': 'cash_merger_entitlement', 'date': day, 'symbol': s,
                        'eligible_quantity': old, 'amount': str(amount), 'cash_available': False})
                elif action['screen_kind'] == 'ONE_TO_ONE_CONTINUITY':
                    events.append({'kind': 'one_to_one_continuity', 'date': day, 'symbol': s})
                else:
                    raise ValueError('Unresolved material action:' + s + ':' + day + ':' + action['screen_kind'])
            for g in gaps.get(day, []):
                qty = positions.get(g['symbol'], 0)
                if not qty:
                    continue
                if (g['symbol'], day) in [('MKTX', '2024-08-12'), ('ETN', '2025-11-05')]:
                    sensitivities.append({'date': day, 'symbol': g['symbol'], 'kind': 'EXCLUDED_PACKAGE_ONLY_DUPLICATE',
                        'quantity': qty, 'potential_direct_net_cash_usd': str(D(str(g['package_amount'])) * qty * D('.7'))})
                else:
                    raise ValueError('Unknown held dividend payment:' + g['symbol'] + ':' + day)
            for dividend in dividends.get(day, []):
                s = dividend['symbol']; qty = positions.get(s, 0)
                if not qty:
                    continue
                due = None
                amount = D(dividend['amount']) * qty * D('.7')
                if dividend['pay_date'] is not None:
                    pay_sessions = calendar().index[calendar().index >= pd.Timestamp(dividend['pay_date'])]
                    due = (calendar().loc[pay_sessions[0], 'close'] + pd.Timedelta(minutes=5)).isoformat()
                elif assumption_case == 'unresolved_cash_zero':
                    amount = D(0)
                row = {'kind': 'dividend', 'symbol': s, 'ex_date': day,
                    'amount': amount, 'eligible_quantity': qty,
                    'gross_per_share': dividend['amount'], 'due_at': due}
                receipts.append(row); events.append({**row, 'kind': 'dividend_entitlement', 'date': day})
            if mode == 'instant_distributions_cf':
                remain = []
                for receipt in receipts:
                    if receipt['kind'] not in ['sale', 'distribution_asset']:
                        cash += receipt['amount']
                        events.append({**receipt, 'receipt_kind': receipt['kind'], 'kind': 'cash_payment',
                                       'date': day, 'counterfactual_instant': True})
                    else:
                        remain.append(receipt)
                receipts = remain
            filled_today = defaultdict(int)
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
                    if qty > positions[s]:
                        raise ValueError('Short or fee borrowing')
                    positions[s] -= qty
                    if mode == 'instant_sales_cf':
                        cash += notional - charge
                    else:
                        receipts.append({'kind': 'sale', 'symbol': s, 'date': day,
                            'amount': notional - charge, 'due_at': settlement('US', day)})
                else:
                    if notional + charge > cash:
                        raise ValueError('Borrowed buying power')
                    positions[s] += qty; cash -= notional + charge
                filled_today[(s, order['side'], order['decision'])] += qty
                fees += charge; turnover += notional
                slip += abs(price - D(prices[s][day]['open'])) * qty
                fills.append({**order, 'date': day, 'quantity': qty, 'price': str(price),
                    'reference_open': prices[s][day]['open'], 'fee': str(charge), 'capacity': str(capacity)})
            for candidate in sell:
                fill(candidate, min(candidate[1], positions[candidate[0]['symbol']]))
            for candidate, qty in affordable_buys([c for c in buy if c[1] > 0], cash, cost_policy):
                fill(candidate, qty)
            pending = []
            for order in orders:
                filled = filled_today[(order['symbol'], order['side'], order['decision'])]
                residual = order['quantity'] - filled
                capacity = int(D(str(prices[order['symbol']][dates[index-1]]['volume'])) * D('.001'))
                execution_audit.append({**order, 'date': day, 'filled': filled, 'unfilled': residual,
                    'volume_limited': max(0, order['quantity']-capacity),
                    'cash_limited': max(0, min(order['quantity'],capacity)-filled) if order['side']=='buy' else 0,
                    'reference_open': prices[order['symbol']][day]['open'],
                    'disposition': 'reissue' if mode=='reissue_day_cf' and day not in decisions else 'expire_or_supersede'})
                if mode == 'reissue_day_cf' and residual:
                    pending.append({**order, 'quantity': residual})
            orders = pending
            settle(day)
            # Model the issuer pay-date close+5min; ordinary dividends can fund
            # only later orders. This never changes same-session opening fills.
            remain = []
            close5 = calendar().loc[pd.Timestamp(day), 'close'] + pd.Timedelta(minutes=5)
            for row in receipts:
                if row['due_at'] and pd.Timestamp(row['due_at']) <= close5:
                    cash += row['amount']; events.append({**row, 'receipt_kind': row['kind'], 'kind': 'cash_payment', 'date': day})
                else:
                    remain.append(row)
            receipts = remain
            nav, security_value, receivable, values = equity(day)
            if cash < 0 or any(q < 0 for q in positions.values()):
                raise ValueError('Negative balance')
            curve.append({'date': day, 'equity': str(nav), 'cash': str(cash), 'receivables': str(receivable),
                'security_value': str(security_value), 'gross': str(security_value / nav),
                'positions': {s: q for s, q in positions.items() if q},
                'distribution_claims': {r['symbol']: str(r['quantity']) for r in receipts if r['kind'] == 'distribution_asset'},
                'marked_values': {s: str(v) for s, v in values.items()}})
            if day in decisions:
                orders = target(day)
        status, failure = 'COMPLETE_MODELED_SCREEN', None
    except ValueError as error:
        status, failure = 'INCOMPLETE_MATERIAL_INPUT_OR_ACTION', str(error)
    summary = {'allocator_version': 'fee_aware_residual_v1', 'mode': mode, 'counterfactual_only': mode not in ['baseline','tracking_rounding'], 'effective_cost_policy': cost_policy, 'strategy': name, 'cost': cost, 'assumption_case': assumption_case, 'status': status, 'failure': failure,
        'full_window': len(curve) == len(dates) - 1, 'session_count': len(curve),
        'last_complete_session': curve[-1]['date'] if curve else None,
        'metrics': metrics(curve) if status == 'COMPLETE_MODELED_SCREEN' else None,
        'fees_usd': str(fees), 'slippage_usd': str(slip), 'traded_notional_usd': str(turnover),
        'fill_count': len(fills), 'direct_minor_sensitivity_usd': str(sum((D(x['potential_direct_net_cash_usd']) for x in sensitivities), D(0))),
        'native_parity_verified': False, 'paper_admitted': False, 'orders_enabled': False}
    return {'summary': summary, 'curve': curve, 'fills': fills, 'events': events, 'sensitivities': sensitivities, 'targets': targets, 'execution_audit': execution_audit}

