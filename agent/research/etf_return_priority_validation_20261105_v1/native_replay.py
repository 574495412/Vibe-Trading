"""Regenerate ETF execution through the unchanged native financial ledger."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import time
import pandas as pd
from .register import HERE, SOURCE, CROSS, read, save, sha
from ..cross_market_promotion_20261104.paper_ledger import Ledger, plain, digest
from ..factor_etf_combinations_20261105_v1.run import calendar, metrics

D = lambda value: Decimal(str(value))


class QuietLedger(Ledger):
    """Avoid unused intermediate snapshots; retain native transaction deep copies."""
    def snapshot(self):
        if getattr(self, '_omit_intermediate_snapshot', False): return None
        return super().snapshot()

    def apply(self, event):
        self._omit_intermediate_snapshot = True
        try:
            super().apply(event)
        finally:
            self._omit_intermediate_snapshot = False


def affordable(quantity, price, cash, fee_rate, minimum, buy):
    low, high = 0, int(quantity)
    while low < high:
        middle = (low + high + 1) // 2
        cost = max(minimum, D(middle) * price * fee_rate) + (D(middle) * price if buy else D(0))
        if cost <= cash: low = middle
        else: high = middle - 1
    return low


def replay(job):
    cost, name = job; started = time.monotonic(); label = cost + '__' + name
    out = HERE / 'native_execution' / label; out.mkdir(exist_ok=False)
    try:
        protocol = read(HERE / 'protocol.json'); settings = protocol['costs'][cost]
        data = read(SOURCE / 'data.json'); symbols = sorted(data['prices'])
        cal = calendar(); days = cal.loc['2015-01-02':'2026-09-30'].index
        formation = read(SOURCE / 'execution/formation.json')
        for filename in ['control_formation.json', 'benchmark_formation.json']:
            for day, row in read(SOURCE / 'execution' / filename).items():
                for strategy, weights in row['weights'].items():
                    if strategy in formation[day]['weights']: assert formation[day]['weights'][strategy] == weights
                    formation[day]['weights'][strategy] = weights
        clocks = read(SOURCE / 'execution/clocks.json')
        data_hash = sha(SOURCE / 'data.json')
        account_policy = {'id': label, 'mode': 'research_validation_paper', 'market': 'US', 'currency': 'USD',
            'symbols': symbols, 'initial_cash': '100000', 'max_target_gross': '1',
            **settings, 'created_at': (cal.loc[pd.Timestamp('2014-12-31'), 'close'] + pd.Timedelta(minutes=5)).isoformat(),
            'orders_enabled': False, 'evidence_type': 'NATIVE_HISTORICAL_MODEL_REPLAY_NOT_BROKER',
            'historical_recording_clock_is_simulated': True,
            'source_sha256': data_hash, 'validation_protocol_sha256': sha(HERE / 'protocol.json')}
        ledger = QuietLedger(account_policy)
        save(out / 'policy.json', account_policy)
        fee_rate, slip, minimum = D(settings['fee_bps']) / 10000, D(settings['slippage_bps']) / 10000, D(settings['minimum_fee'])
        receipt_keys, due_dates = {}, {}; orders, curve, parity = [], [], []
        reference = read(SOURCE / 'execution' / label / 'account.json')
        reference_orders = defaultdict(list)
        for order in reference['orders']: reference_orders[order['day']].append(order)
        restart = {'performed': False}; previous_day = '2014-12-31'

        def emit(event):
            event.update(source_sha256=data_hash, source_path=str(SOURCE / 'data.json'),
                         historical_recording_clock_is_simulated=True)
            ledger.apply(event)

        def target(day):
            session = pd.Timestamp(day); following = cal.index[cal.index.get_loc(session) + 1]
            known = cal.loc[session, 'close'] + pd.Timedelta(minutes=6)
            weights = {s: str(formation[day]['weights'][name].get(s, 0)) for s in symbols}
            emit({'id': label + ':target:' + day, 'kind': 'target', 'known_at': known.isoformat(),
                'signal_at': cal.loc[session, 'close'].isoformat(), 'execute_at': cal.loc[following, 'open'].isoformat(),
                'expires_at': cal.loc[following, 'close'].isoformat(), 'decision_session': day,
                'weights': weights, 'marks': {s: data['prices'][s][day]['close'] for s in symbols},
                'rules': {s: {'known_at': known.isoformat(), 'valid_from': known.isoformat(),
                    'valid_until': (cal.loc[following, 'close'] + pd.Timedelta(seconds=1)).isoformat(),
                    'step': '1', 'min_qty': '1', 'min_notional': '0'} for s in symbols}})

        target(previous_day)
        for index, date in enumerate(days):
            day = str(date.date()); opening, close = cal.loc[date, 'open'], cal.loc[date, 'close']
            received = (close + pd.Timedelta(minutes=5)).isoformat()
            before_positions = dict(ledger.positions)
            prior_nav = ledger.equity()
            for symbol in symbols:
                action = data['dividends'][symbol].get(day)
                if action is None: continue
                key = label + ':div:' + symbol + ':' + day
                receipt_keys[key] = symbol + ':div:' + day
                due_dates[key] = clocks['payments'][symbol + ':' + day]
                emit({'id': key, 'kind': 'dividend_entitlement', 'known_at': received,
                    'entitlement_at': opening.isoformat(), 'symbol': symbol,
                    'eligible_quantity': str(ledger.positions[symbol]),
                    'net_per_share': str(D(action['amount']) * D('.7')),
                    'modeled_due_session': due_dates[key], 'canonical_receipt_key': receipt_keys[key]})
            active = sorted(ledger.book.open_orders(), key=lambda order: (order.request.side == 'buy', order.request.symbol))
            for order in active:
                symbol, buy = order.request.symbol, order.request.side == 'buy'
                side = 1 if buy else -1
                bar, prior = data['prices'][symbol][day], data['prices'][symbol][previous_day]
                assert ledger.schedules[order.order_id]['execute_at'] == opening.isoformat()
                capacity = int(D(prior['volume']) * D('.001')) if D(bar['volume']) > 0 else 0
                requested = int(order.request.qty - order.filled_qty)
                price = D(bar['open']) * (1 + slip * side)
                quantity = affordable(min(requested, capacity), price, ledger.cash, fee_rate, minimum, buy)
                expected = next(o for o in reference_orders[day] if o['symbol'] == symbol)
                desired = int(before_positions[symbol]) + side * requested
                record = {'decision_day': previous_day, 'day': day, 'symbol': symbol, 'side': side,
                    'prior_nav': str(prior_nav), 'weight': str(formation[previous_day]['weights'][name].get(symbol, 0)),
                    'desired': desired, 'requested': requested, 'capacity': capacity,
                    'filled': quantity, 'expired': requested - quantity, 'price': str(price)}
                for field in ['decision_day', 'day', 'symbol', 'side', 'desired', 'requested', 'capacity', 'filled', 'expired']:
                    assert record[field] == expected[field], (label, day, symbol, field, record[field], expected[field])
                assert price == D(expected['price'])
                assert abs(prior_nav - D(expected['prior_nav'])) < D('1e-20')
                orders.append(record)
                if not quantity: continue
                event_id = label + ':fill:' + day + ':' + symbol
                due_day = clocks['settlements'][day]
                receipt_keys[event_id] = symbol + ':sale:' + day; due_dates[event_id] = due_day
                emit({'id': event_id, 'kind': 'fill', 'known_at': received, 'execution_at': opening.isoformat(),
                    'order_id': order.order_id, 'symbol': symbol, 'side': side, 'quantity': str(quantity),
                    'price': str(price), 'observed_capacity': str(capacity),
                    'settles_at': cal.loc[pd.Timestamp(due_day), 'close'].isoformat(),
                    'slippage': str(D(quantity) * D(bar['open']) * slip),
                    'modeled_due_session': due_day, 'canonical_receipt_key': receipt_keys[event_id]})
            assert len(active) == len(reference_orders[day]), (label, day, 'all requests')
            emit({'id': label + ':mark:' + day, 'kind': 'mark', 'known_at': received,
                'valuation_at': close.isoformat(), 'marks': {s: data['prices'][s][day]['close'] for s in symbols}})
            for key, receipt in list(ledger.receivables.items()):
                if receipt['kind'] == 'dividend' and due_dates[key] is not None and due_dates[key] <= day:
                    emit({'id': key + ':payment', 'kind': 'dividend_payment', 'known_at': received,
                        'entitlement_id': key, 'amount': str(receipt['amount']), 'modeled_due_session': due_dates[key]})
            emit({'id': label + ':expire:' + day, 'kind': 'close_session', 'known_at': received,
                'session_close_at': (close + pd.Timedelta(minutes=5)).isoformat()})
            market = sum(ledger.positions[s] * D(data['prices'][s][day]['close']) for s in symbols)
            claims = {receipt_keys[k]: {'kind': r['kind'], 'amount': str(r['amount']), 'due': due_dates[k]}
                      for k, r in ledger.receivables.items()}
            nav = ledger.equity()
            row = {'date': day, 'nav': str(nav), 'cash': str(ledger.cash), 'market_value': str(market),
                'receivables': claims, 'positions': {s: int(q) for s, q in ledger.positions.items()},
                'gross': str(market / nav), 'native_event_head': ledger.head}
            original = reference['curve'][index]
            assert row['date'] == original['date'] and row['positions'] == original['positions']
            error = max(abs(D(row[k]) - D(original[k])) for k in ['nav', 'cash', 'market_value', 'gross'])
            assert error < D('1e-20'), (label, day, 'daily financial state', error)
            assert set(claims) == set(original['receivables']), (label, day, 'receivable keys')
            for key, claim in claims.items():
                old = original['receivables'][key]
                assert claim['kind'] == old['kind'] and claim['due'] == old['due']
                assert abs(D(claim['amount']) - D(old['amount'])) < D('1e-20')
            curve.append(row); parity.append(str(error))
            if day in formation and index != len(days) - 1: target(day)
            if (cost, name, day) == ('base', 'quality_momentum', '2020-12-31'):
                file = out / 'restart_checkpoint.json'
                save(file, {'policy': account_policy, 'events': plain(ledger.events), 'snapshot': ledger.snapshot()})
                persisted = read(file)
                ledger = QuietLedger.restore(persisted['policy'], persisted['events'], persisted['snapshot'])
                before = ledger.snapshot(); last_event = persisted['events'][-1]
                ledger.apply(last_event)
                assert ledger.snapshot() == before
                altered = {**last_event, 'weights': {**last_event['weights'], 'QUAL': '.4'}}
                try: ledger.apply(altered)
                except ValueError as error: assert 'reused' in str(error)
                else: raise AssertionError('Conflicting duplicate accepted')
                assert ledger.snapshot() == before
                restart = {'performed': True, 'at': day, 'checkpoint_sha256': sha(file),
                    'open_orders_at_restart': len(ledger.book.open_orders()),
                    'events_replayed': len(ledger.events), 'idempotence_and_conflicting_retry_checked': True,
                    'continued_to_full_terminal_comparison': True}
            previous_day = day
            if (index + 1) % 1000 == 0: print({'account': label, 'sessions_native_verified': index + 1}, flush=True)
        assert len(curve) == len(reference['curve']) == 2953
        modeled = {'curve': curve, 'orders': orders, 'events': [{'kind': 'fill', 'quantity': int(D(f['quantity'])),
            'price': f['price'], 'fee': str(f['fee']), 'slippage': f['slippage']} for f in ledger.fills]}
        summary = {'name': name, 'cost': cost, **metrics(modeled)}
        expected_summary = read(SOURCE / 'execution' / label / 'summary.json')
        for key in ['return', 'cagr', 'max_close_drawdown', 'fees', 'slippage', 'average_gross']:
            assert abs(summary[key] - expected_summary[key]) < 1e-10, (label, key)
        assert summary['fills'] == expected_summary['fills']
        snapshot = ledger.snapshot()
        audit = {'status': 'PASS_NATIVE_LEDGER_VS_FROZEN_ETF_ACCOUNT', 'account': label,
            'daily_states_verified': len(curve), 'requested_orders_verified': len(orders), 'fills_verified': len(ledger.fills),
            'max_daily_financial_difference': str(max(D(x) for x in parity)),
            'native_core_unchanged': True, 'native_orderbook_orders': len(ledger.book.orders),
            'restart': restart, 'source_account_sha256': sha(SOURCE / 'execution' / label / 'account.json'),
            'broker_execution_verified': False, 'historical_recording_clock_is_simulated': True,
            'orders_enabled': False}
        save(out / 'events_and_snapshot.json', {'events': plain(ledger.events), 'snapshot': snapshot})
        save(out / 'daily_curve.json', curve); save(out / 'orders.json', orders)
        save(out / 'summary.json', summary); save(out / 'audit.json', audit)
        return {'account': label, 'elapsed_seconds': time.monotonic() - started, 'audit': audit, 'summary': summary}
    except Exception as error:
        save(out / 'failure.json', {'at_utc': datetime.now(timezone.utc).isoformat(), 'error': f'{type(error).__name__}: {error}'})
        raise


def worker(job):
    with localcontext() as context:
        context.prec = 40
        return replay(job)


def run():
    protocol = read(HERE / 'protocol.json')
    assert all(sha(p) == h for p, h in protocol['sources'].items())
    assert read(HERE / 'mandate_review.json')['candidates_passing_historical_mandate'] == ['quality_momentum']
    out = HERE / 'native_execution'; out.mkdir(exist_ok=False)
    save(out / 'implementation_seal.json', {'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'runner_sha256': sha(__file__), 'protocol_sha256': sha(HERE / 'protocol.json'),
        'candidate_rules_or_costs_changed': False, 'economic_results_already_seen': True,
        'accounts': 10, 'workers': 4, 'orders_enabled': False})
    results, failures = [], []
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(worker, (cost, name)): (cost, name)
                   for cost in protocol['costs'] for name in protocol['native_validation_accounts']}
        for future in as_completed(futures):
            try:
                result = future.result(); results.append(result)
                print({'completed': result['account'], 'seconds': result['elapsed_seconds'], 'done': len(results)}, flush=True)
            except Exception as error:
                failure = {'account': futures[future], 'error': f'{type(error).__name__}: {error}'}
                failures.append(failure); print(failure, flush=True)
    save(out / 'summary.json', {'status': 'PASS_ALL_NATIVE_ETF_PARITY' if not failures and len(results) == 10 else 'INCOMPLETE_NATIVE_PARITY',
        'completed_at_utc': datetime.now(timezone.utc).isoformat(), 'accounts': results, 'failures': failures,
        'orders_enabled': False})
    if failures: raise RuntimeError('Native failures preserved')


if __name__ == '__main__': run()
