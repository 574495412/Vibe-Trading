"""Isolated execution diagnostic derived from the sealed trend screening engine."""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import pandas as pd
from .register import HERE, TREND, read, save, sha
from ..broad_trend_combinations_20261105_v1.screen_spinoff_v2 import load, metrics, valid, split_pending
from ..cross_market_promotion_20261104.validation_accounts import affordable_buys, fee
from ..us_factor_promotion_20261104.historical_execution import calendar, settlement

D = Decimal

def execute(name, cost, prices, actions, dividends, gaps, decisions, cost_policy, assumption_case='standard', execution_mode='day'):
    assert execution_mode in ['day', 'settlement_completion']
    universe = [s for s in prices if any(D(r['allocations'][name]['weights'].get(s, '0')) for r in decisions.values())]
    positions = dict.fromkeys(universe, 0)
    cash = D(100000)
    receipts, fills, events, curve, sensitivities = [], [], [], [], []
    fees = D(0)
    slip = D(0)
    turnover = D(0)
    orders = []
    deferred_orders = []
    retry_date = None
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
                child = rec['symbol']; assert child not in values
                values[child] = D(0) if assumption_case == 'unresolved_cash_zero' else rec['quantity'] * D(prices[child][day]['close'])
        securities = sum(values.values(), D(0))
        receivable = sum((r['amount'] for r in receipts if r['kind'] != 'distribution_asset'), D(0))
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
            if retry_date == day:
                assert not orders, 'Completion overlaps a new target'
                orders = deferred_orders
                deferred_orders, retry_date = [], None
                events.append({'kind': 'completion_attempt', 'date': day, 'orders': [dict(o) for o in orders], 'settled_cash_usd': str(cash)})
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
                relevant = bool(positions[s] or any(o['symbol'] == s for o in orders + deferred_orders))
                if not relevant:
                    continue
                if action['screen_kind'] == 'SPLIT':
                    old = positions[s]
                    split_pending(orders + deferred_orders, positions, s, action['ratio'])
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
                    for order in orders + deferred_orders:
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
                elif action['screen_kind'] == 'FIXED_GROSS_CASH_MERGER_RECEIVABLE':
                    old = positions[s]; positions[s] = 0
                    orders = [o for o in orders if o['symbol'] != s]
                    deferred_orders = [o for o in deferred_orders if o['symbol'] != s]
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
            sell, buy = [], []
            for order in sorted(orders, key=lambda x: (x['side'] == 'buy', x['symbol'])):
                order['filled_this_attempt'] = 0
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
                order['filled_this_attempt'] += qty
            for candidate in sell:
                fill(candidate, min(candidate[1], positions[candidate[0]['symbol']]))
            for candidate, qty in affordable_buys([c for c in buy if c[1] > 0], cash, cost_policy):
                fill(candidate, qty)
            if execution_mode == 'settlement_completion' and orders and not any(o.get('completion_attempt') for o in orders):
                assert not deferred_orders
                for order in orders:
                    remaining_quantity = order['quantity'] - order['filled_this_attempt']
                    if order['side'] == 'buy' and remaining_quantity > 0:
                        deferred_orders.append({k: v for k, v in order.items() if k != 'filled_this_attempt'})
                        deferred_orders[-1].update(quantity=remaining_quantity, completion_attempt=True)
                if deferred_orders:
                    sale_clocks = [pd.Timestamp(r['due_at']) for r in receipts if r['kind'] == 'sale' and r.get('date') == day]
                    latest_due = max(sale_clocks) if sale_clocks else calendar().loc[pd.Timestamp(day), 'close']
                    available_sessions = cal.index[cal['open'] > latest_due]
                    if len(available_sessions):
                        retry_date = str(available_sessions[0].date())
                        events.append({'kind': 'completion_scheduled', 'date': day, 'execute_date': retry_date,
                            'original_buy_remainders': [dict(o) for o in deferred_orders],
                            'sale_settlement_clocks': [x.isoformat() for x in sale_clocks]})
                    else:
                        deferred_orders = []
            orders = []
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
                assert not deferred_orders, 'Pending completion overlaps a new decision'
                orders = target(day)
        status, failure = 'COMPLETE_MODELED_SCREEN', None
    except ValueError as error:
        status, failure = 'INCOMPLETE_MATERIAL_INPUT_OR_ACTION', str(error)
    summary = {'strategy': name, 'cost': cost, 'assumption_case': assumption_case, 'status': status, 'failure': failure,
        'execution_mode': execution_mode,
        'full_window': len(curve) == len(dates) - 1, 'session_count': len(curve),
        'last_complete_session': curve[-1]['date'] if curve else None,
        'metrics': metrics(curve) if status == 'COMPLETE_MODELED_SCREEN' else None,
        'fees_usd': str(fees), 'slippage_usd': str(slip), 'traded_notional_usd': str(turnover),
        'fill_count': len(fills), 'direct_minor_sensitivity_usd': str(sum((D(x['potential_direct_net_cash_usd']) for x in sensitivities), D(0))),
        'native_parity_verified': False, 'paper_admitted': False, 'orders_enabled': False}
    return {'summary': summary, 'curve': curve, 'fills': fills, 'events': events, 'sensitivities': sensitivities}


def run():
    protocol = read(HERE / 'protocol.json')
    for path, digest in protocol['sources'].items():
        assert sha(path) == digest, path
    out = HERE / 'runs'
    out.mkdir(exist_ok=False)
    save(out / 'implementation_seal.json', {'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'protocol_sha256': sha(HERE / 'protocol.json'),
        'base_engine_sha256': sha(TREND / 'screen_spinoff_v2.py'),
        'new_diagnostic_returns_computed_before_seal': False})
    prices, actions, dividends, gaps = load()
    decisions = read(TREND / 'formation/decisions.json')
    summaries = []
    for mode in protocol['execution_modes']:
        for cost, spec in protocol['costs'].items():
            for name in protocol['portfolios']:
                with localcontext() as context:
                    context.prec = 40
                    result = execute(name, cost, prices, actions, dividends, gaps, decisions, spec, execution_mode=mode)
                from ..cross_market_promotion_20261104.paper_ledger import plain
                save(out / (mode + '__' + cost + '__' + name + '.json'), plain(result))
                summaries.append(result['summary'])
                print(result['summary'], flush=True)
    save(out / 'summary.json', {'status': 'DIAGNOSTIC_ONLY_NO_FACTOR_PROMOTION', 'accounts': summaries,
        'code_sha256': sha(__file__), 'orders_enabled': False})


if __name__ == '__main__':
    run()
