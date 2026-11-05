"""Capital-only sensitivity; original strategy and fee assumptions unchanged."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
from pathlib import Path

from .account_1000 import simulate
from ..factor_etf_combinations_20261105_v1.run import calendar
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'factor_etf_combinations_20261105_v1'
D = lambda x: Decimal(str(x))


def audit(result, data, settings, clocks, formation, name):
    """Rebuild the cash, inventory and claims from frozen raw data and events."""
    cash = D(1000); positions = {s: 0 for s in data['prices']}; claims = {}
    grouped = defaultdict(list)
    for event in result['events']:
        grouped[event['day']].append(event)
    prior, prior_nav = '2014-12-31', D(1000)
    requests = defaultdict(list)
    for request in result['orders']:
        requests[request['day']].append(request)
    checked_fills = 0
    with localcontext() as context:
        context.prec = 40
        for row in result['curve']:
            day = row['date']; opening_positions = dict(positions)
            expected_symbols = set()
            if prior in formation:
                w = formation[prior]['weights'][name]
                for symbol in positions:
                    desired = int(D(w.get(symbol, 0)) * prior_nav / D(data['prices'][symbol][prior]['close']))
                    if desired != positions[symbol]:
                        expected_symbols.add(symbol)
            assert {r['symbol'] for r in requests[day]} == expected_symbols
            for request in requests[day]:
                s = request['symbol']; weight = formation[prior]['weights'][name].get(s, 0)
                desired = int(D(weight) * prior_nav / D(data['prices'][s][prior]['close']))
                assert request['desired'] == desired
                assert request['requested'] == abs(desired - opening_positions[s])
                cap = int(D(data['prices'][s][prior]['volume']) * D('.001')) if D(data['prices'][s][day]['volume']) > 0 else 0
                assert request['capacity'] == cap and request['filled'] <= min(cap, request['requested'])
                assert request['expired'] == request['requested'] - request['filled']
            for event in grouped[day]:
                kind = event['kind']
                if kind == 'release':
                    claim = claims.pop(event['id'])
                    assert claim['due'] <= day and D(claim['amount']) == D(event['amount'])
                    cash += D(claim['amount'])
                elif kind == 'dividend':
                    symbol = event['symbol']; action = data['dividends'][symbol][day]
                    value = D(action['amount']) * D('.7') * opening_positions[symbol]
                    assert event['quantity'] == opening_positions[symbol] and D(event['amount']) == value
                    assert event['due'] == clocks['payments'][symbol + ':' + day]
                    claims[event['id']] = {'kind': 'dividend', 'amount': str(value), 'due': event['due']}
                elif kind == 'fill':
                    s, side, quantity = event['symbol'], event['side'], event['quantity']
                    price = D(data['prices'][s][day]['open']) * (1 + D(settings['slippage_bps']) / 10000 * side)
                    fee = max(D(settings['minimum_fee']), price * quantity * D(settings['fee_bps']) / 10000)
                    assert D(event['price']) == price and D(event['fee']) == fee
                    assert quantity == next(o['filled'] for o in requests[day] if o['symbol'] == s)
                    cash -= fee; positions[s] += side * quantity
                    if side == 1:
                        cash -= quantity * price
                    else:
                        assert event['due'] == clocks['settlements'][day]
                        claims[s + ':sale:' + day] = {'kind': 'sale', 'amount': str(quantity * price), 'due': event['due']}
                    checked_fills += 1
                else:
                    raise AssertionError(kind)
                assert cash >= 0 and min(positions.values()) >= 0
            nav = cash + sum(positions[s] * D(data['prices'][s][day]['close']) for s in positions) + sum((D(c['amount']) for c in claims.values()), D(0))
            assert cash == D(row['cash']) and positions == row['positions'] and nav == D(row['nav'])
            assert set(claims) == set(row['receivables'])
            for key, claim in claims.items():
                old = row['receivables'][key]
                assert claim['kind'] == old['kind'] and claim['due'] == old['due'] and D(claim['amount']) == D(old['amount'])
            prior, prior_nav = day, nav
    return {'status': 'PASS_CASH_POSITIONS_CLAIMS_NAV_AND_REQUESTS', 'daily_states': len(result['curve']),
            'fills': checked_fills, 'requests': len(result['orders']), 'initial_capital': 1000}


def metrics(result):
    from datetime import date
    rows = result['curve']; values = [D(1000)] + [D(r['nav']) for r in rows]
    peak = values[0]; dd = D(0)
    for value in values:
        peak = max(peak, value); dd = max(dd, 1 - value / peak)
    total = values[-1] / values[0] - 1
    duration = (date.fromisoformat(rows[-1]['date']) - date.fromisoformat(rows[0]['date'])).days + 1
    blocks = {}; previous = D(1000)
    for name, end in [('2015_2018', '2018-12-31'), ('2019_2022', '2022-12-31'), ('2023_2026Sep', '2026-09-30')]:
        final = D([r for r in rows if r['date'] <= end][-1]['nav'])
        blocks[name] = float(final / previous - 1); previous = final
    return {'return': float(total), 'cagr': float((1 + float(total)) ** (365.2425 / duration) - 1),
            'max_close_drawdown': float(dd), 'end_nav': str(values[-1]), 'block_returns': blocks,
            'average_actual_gross': float(sum(D(r['gross']) for r in rows) / len(rows)),
            'fees': str(sum((D(e['fee']) for e in result['events'] if e['kind'] == 'fill'), D(0))),
            'slippage': str(sum((D(e['slippage']) for e in result['events'] if e['kind'] == 'fill'), D(0)))}


def main():
    protocol = read(HERE / 'protocol.json')
    assert sha(HERE / 'account_1000.py') == protocol['adapted_sha256']
    assert sha(SOURCE / 'account.py') == protocol['source_sha256']
    data, clocks = read(SOURCE / 'data.json'), read(SOURCE / 'execution/clocks.json')
    formation = read(SOURCE / 'execution/formation.json')
    for filename in ['control_formation.json', 'benchmark_formation.json']:
        for day, row in read(SOURCE / 'execution' / filename).items():
            formation[day]['weights'].update(row['weights'])
    sessions = [str(d.date()) for d in calendar().loc['2015-01-02':'2026-09-30'].index]
    pay = {tuple(k.split(':')): v for k, v in clocks['payments'].items()}
    costs = read(SOURCE / 'protocol.json')['costs']
    out = HERE / 'capital_execution'; out.mkdir(exist_ok=False)
    save(out / 'input_seal.json', {'at_utc': datetime.now(timezone.utc).isoformat(),
        'inputs': {str(SOURCE / p): sha(SOURCE / p) for p in ['data.json', 'execution/clocks.json', 'execution/formation.json',
                   'execution/control_formation.json', 'execution/benchmark_formation.json', 'protocol.json']},
        'registered_before_results': sha(HERE / 'protocol.json'), 'runner_sha256': sha(__file__), 'real_orders': False})
    summaries = []
    for cost in protocol['cost_cases']:
        for name in protocol['accounts']:
            label = cost + '__' + name; folder = out / label; folder.mkdir()
            account = simulate(name, costs[cost], data, formation, sessions, clocks['settlements'], pay)
            verification = audit(account, data, costs[cost], clocks, formation, name)
            summary = {'account': label, 'name': name, 'cost': cost, 'initial_capital': 1000,
                       **metrics(account), 'audit': verification, 'actual_broker_fees': False,
                       'native_engine_parity_for_this_capital_verified': False, 'orders_enabled': False}
            save(folder / 'account.json', account); save(folder / 'summary.json', summary)
            summaries.append(summary); print(summary, flush=True)
    save(out / 'summary.json', {'completed_at_utc': datetime.now(timezone.utc).isoformat(), 'accounts': summaries,
         'status': 'CAPITAL_ONLY_MODEL_SENSITIVITY_COMPLETE_NOT_BROKER_EXECUTION', 'orders_enabled': False})


if __name__ == '__main__':
    main()
