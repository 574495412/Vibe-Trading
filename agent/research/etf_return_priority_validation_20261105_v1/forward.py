"""Independent, order-disabled forward observation for the admitted ETF cohort."""
import copy
from datetime import datetime, timezone
import fcntl
from pathlib import Path

from ..cross_market_promotion_20261104.paper_store import Store, immutable_json
from ..cross_market_promotion_20261104.paper_ledger import D, instant, plain
from ..cross_market_promotion_20261104.observer_supervisor import save_state
from .forward_sources import capture, read, sha, now, SYMBOLS
from .native_replay import affordable

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / 'paper_runtime'


def calendar_after(calendar, day):
    days = sorted(calendar)
    return days[days.index(day) + 1]


def payment_session(calendar, day):
    return next(d for d in sorted(calendar) if d >= day)


def completed_sessions(calendar, timestamp):
    # Five minutes after the full exchange session; intraday bars are ineligible.
    return [d for d in sorted(calendar) if instant(calendar[d]['close']).timestamp() + 300 <= instant(timestamp).timestamp()]


def last_session(ledger):
    return next((e['processed_session'] for e in reversed(ledger.events)
                 if e['kind'] == 'source_checkpoint' and 'processed_session' in e), None)


def session_events(ledger, pack, calendar, recorded_at, source_path, source_sha256, weights, first_decision):
    """Construct one atomic session batch; target time is real observation time.

    Only fills for targets already persisted before their execution window are
    modeled. Late/missing exposed sessions require review instead of backfill.
    """
    day = pack['session']; following = calendar_after(calendar, day)
    opening, close = calendar[day]['open'], calendar[day]['close']
    if instant(recorded_at) < instant(pack['captured_at_utc']) or instant(recorded_at).timestamp() < instant(close).timestamp() + 300:
        raise ValueError('Source unavailable or session not completed')
    prior_day = last_session(ledger)
    exposed = any(ledger.positions.values()) or bool(ledger.book.open_orders()) or bool(ledger.receivables)
    if prior_day is not None and calendar_after(calendar, prior_day) != day and exposed:
        raise ValueError('MISSED_SESSION_WITH_EXPOSURE_REQUIRES_REVIEW')
    if exposed and instant(recorded_at) >= instant(calendar[following]['open']):
        raise ValueError('LATE_EXPOSED_SESSION_REQUIRES_REVIEW')
    if prior_day is not None and prior_day >= day:
        raise ValueError('Session already recorded or out of order')
    if set(pack['bars']) != set(SYMBOLS) or set(ledger.positions) != set(SYMBOLS):
        raise ValueError('Fixed paper universe mismatch')
    candidate = copy.deepcopy(ledger); events = []
    prefix = ledger.policy['id']

    def emit(event):
        event.update(known_at=recorded_at, source_path=str(source_path), source_sha256=source_sha256,
                     historical_recording_clock_is_simulated=False,
                     source_captured_at_utc=pack['captured_at_utc'])
        candidate.apply(event); events.append(event)

    # A later issuer revision is evidence requiring reconciliation, never a
    # silent rewrite of dividends that have already affected this account.
    for event in ledger.events:
        if event['kind'] != 'dividend_entitlement':
            continue
        item = pack['dividends'][event['symbol']].get(event['ex_session'])
        if item is None or D(item['amount']) != D(event['gross_per_share']) or item['pay_date'] != event['issuer_pay_date']:
            raise ValueError('Previously observed issuer dividend revised')
    for s in SYMBOLS:
        action = pack['dividends'][s].get(day)
        if action is None or not candidate.positions[s]:
            continue
        emit({'id': prefix + ':div:' + s + ':' + day, 'kind': 'dividend_entitlement',
              'entitlement_at': opening, 'symbol': s, 'eligible_quantity': str(candidate.positions[s]),
              'gross_per_share': action['amount'], 'net_per_share': str(D(action['amount']) * D('.7')),
              'issuer_pay_date': action['pay_date'], 'ex_session': day,
              'modeled_due_session': payment_session(calendar, action['pay_date'])})
    fee = D(ledger.policy['fee_bps']) / 10000
    slip = D(ledger.policy['slippage_bps']) / 10000
    minimum = D(ledger.policy['minimum_fee'])
    for order in sorted(candidate.book.open_orders(), key=lambda o: (o.request.side == 'buy', o.request.symbol)):
        s = order.request.symbol; buy = order.request.side == 'buy'; side = 1 if buy else -1
        if instant(candidate.schedules[order.order_id]['execute_at']) != instant(opening):
            raise ValueError('Open order does not belong to this session')
        if pack['previous_session'] not in pack['bars'][s]:
            raise ValueError('Prior volume unavailable; no fabricated capacity')
        bar, previous = pack['bars'][s][day], pack['bars'][s][pack['previous_session']]
        capacity = int(D(previous['volume']) * D('.001')) if D(bar['volume']) > 0 else 0
        price = D(bar['open']) * (1 + slip * side)
        remaining = int(order.request.qty - order.filled_qty)
        quantity = affordable(min(remaining, capacity), price, candidate.cash, fee, minimum, buy)
        if not quantity:
            continue
        emit({'id': prefix + ':fill:' + day + ':' + s, 'kind': 'fill', 'execution_at': opening,
              'order_id': order.order_id, 'symbol': s, 'side': side, 'quantity': str(quantity),
              'price': str(price), 'observed_capacity': str(capacity),
              'settles_at': calendar[calendar[day]['settlement_session']]['close'],
              'slippage': str(D(quantity) * D(bar['open']) * slip)})
    marks = {s: pack['bars'][s][day]['close'] for s in SYMBOLS}
    emit({'id': prefix + ':mark:' + day, 'kind': 'mark', 'valuation_at': close, 'marks': marks})
    entitlement_events = {e['id']: e for e in candidate.events if e['kind'] == 'dividend_entitlement'}
    for key, receipt in list(candidate.receivables.items()):
        if receipt['kind'] == 'dividend' and entitlement_events[key]['modeled_due_session'] <= day:
            emit({'id': key + ':payment', 'kind': 'dividend_payment', 'entitlement_id': key,
                  'amount': str(receipt['amount']), 'modeled_due_session': entitlement_events[key]['modeled_due_session']})
    emit({'id': prefix + ':expire:' + day, 'kind': 'close_session', 'session_close_at': recorded_at})
    month_end = following[:7] != day[:7]
    decision = 'NOT_A_DECISION_SESSION'
    if month_end and day >= first_decision:
        if instant(recorded_at) < instant(calendar[following]['open']):
            emit({'id': prefix + ':target:' + day, 'kind': 'target', 'signal_at': close,
                  'execute_at': calendar[following]['open'], 'expires_at': calendar[following]['close'],
                  'decision_session': day, 'weights': {s: str(weights.get(s, 0)) for s in SYMBOLS}, 'marks': marks,
                  'rules': {s: {'known_at': recorded_at, 'valid_from': recorded_at,
                               'valid_until': calendar[calendar_after(calendar, following)]['open'],
                               'step': '1', 'min_qty': '1', 'min_notional': '0'} for s in SYMBOLS}})
            decision = 'TARGET_RECORDED_BEFORE_FUTURE_OPEN'
        else:
            decision = 'MISSED_DECISION_NO_BACKFILLED_TARGET'
    emit({'id': prefix + ':session:' + day, 'kind': 'source_checkpoint', 'processed_session': day,
          'decision_status': decision, 'previous_observed_session': prior_day,
          'cash_only_gap': prior_day is not None and calendar_after(calendar, prior_day) != day})
    return events


def account_status(directory):
    with Store(directory) as store:
        ledger = store.ledger
        values = [D(ledger.policy['initial_cash'])] + [D(r['equity']) for r in ledger.curve if r['equity'] is not None]
        peak = values[0]; maximum = D(0)
        for value in values:
            peak = max(peak, value); maximum = max(maximum, 1 - value / peak)
        equity = ledger.equity()
        return plain({'id': ledger.policy['id'], 'last_session': last_session(ledger),
                      'cash': ledger.cash, 'equity': equity, 'positions': ledger.positions,
                      'receivables': ledger.receivables, 'fill_count': len(ledger.fills),
                      'open_orders': len(ledger.book.open_orders()), 'event_head': ledger.head,
                      'observed_return': None if equity is None else equity / D(ledger.policy['initial_cash']) - 1,
                      'maximum_observed_close_drawdown': maximum, 'drawdown35_alert': maximum > D('.35'),
                      'historical_returns_inherited': False, 'broker_authenticated': False})


def runtime_plan():
    plan_path = HERE / 'paper_protocol.json'
    plan = read(plan_path)
    hashes = dict(plan['source_hashes'])
    release_path = HERE / 'paper_transport_release_v2.json'
    if release_path.exists():
        release = read(release_path)
        if release['paper_protocol_sha256'] != sha(plan_path) or release['prior_source_hashes'] != hashes:
            raise ValueError('Implementation release is not bound to the original paper policy')
        if release['economic_or_account_policy_changed'] is not False:
            raise ValueError('Transport release cannot change economic/account policy')
        for path, expected in release['archived_previous_sources'].items():
            if sha(path) != expected:
                raise ValueError('Previous source version archive changed')
        hashes.update(release['replacement_hashes'])
    for path, expected in hashes.items():
        if sha(path) != expected:
            raise ValueError('Pinned forward source changed: ' + path)
    return plan, sha(release_path) if release_path.exists() else None


def step(root=RUNTIME):
    plan, release_sha256 = runtime_plan()
    calendar = read(HERE / 'paper_calendar.json')
    stamp = now(); completed = completed_sessions(calendar, stamp)
    status = {'checked_at_utc': stamp, 'candidate_admission': 'ADMITTED_INDEPENDENT_MODEL_PAPER',
              'orders_enabled': False, 'broker_authenticated': False, 'production_eligible': False,
              'first_decision_session': plan['first_decision_session'],
              'first_execution_session': plan['first_execution_session'],
              'model': 'PUBLIC_DAILY_OHLC_WITH_FROZEN_COSTS_NOT_VENUE_FILLS',
              'implementation_release_sha256': release_sha256}
    processed = []
    if not completed:
        status['state'] = 'WAIT_POST_SPLIT_COMPLETED_SESSION'
    else:
        session = completed[-1]
        if session >= sorted(calendar)[-2]:
            raise ValueError('Calendar renewal requires an explicit version')
        account_rows = {name: account_status(root / 'accounts' / name) for name in plan['accounts']}
        pending = [name for name, row in account_rows.items() if row['last_session'] != session]
        if pending:
            path = root / 'sessions' / (session + '.json')
            if not path.exists():
                previous = (sorted(calendar)[sorted(calendar).index(session) - 1] if session != sorted(calendar)[0] else '2026-11-04')
                captured = capture(root, session, previous)
                immutable_json(path, {'session': session, 'pack_path': str(captured), 'pack_sha256': sha(captured)})
            receipt = read(path); pack_path = Path(receipt['pack_path'])
            if sha(pack_path) != receipt['pack_sha256']:
                raise ValueError('Forward session pack changed')
            pack = read(pack_path)
            if not all(sha(p) == h for p, h in pack['source_paths'].items()):
                raise ValueError('Captured raw forward source changed')
            for name in pending:
                with Store(root / 'accounts' / name) as store:
                    events = session_events(store.ledger, pack, calendar, now(), pack_path, receipt['pack_sha256'],
                                            plan['accounts'][name]['weights'], plan['first_decision_session'])
                    for event in events:
                        event['implementation_release_sha256'] = release_sha256
                    store.apply_many(events)
                processed.append(name)
        status.update(state='OBSERVING', latest_completed_session=session, processed_accounts_this_step=processed)
    status['accounts'] = {name: account_status(root / 'accounts' / name) for name in plan['accounts']}
    status['new_model_fills'] = sum(row['fill_count'] for row in status['accounts'].values())
    status['post_split_unit_check'] = 'WAIT_FIRST_COMPLETED_CAPTURE' if not completed or not any(r['last_session'] for r in status['accounts'].values()) else 'PASSED_FOR_OBSERVED_SESSIONS'
    if any(row['drawdown35_alert'] for row in status['accounts'].values()):
        status['state'] = 'DRAWDOWN35_ALERT_CONTINUE_FROZEN_OBSERVATION'
    save_state(root / 'status.json', status)
    return status


def main():
    RUNTIME.mkdir(exist_ok=True)
    with (RUNTIME / 'step.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            result = step()
        except Exception as error:
            previous = read(RUNTIME / 'status.json') if (RUNTIME / 'status.json').exists() else {}
            previous.update(checked_at_utc=now(), state='SOURCE_OR_EXECUTION_REVIEW_REQUIRED',
                            error=type(error).__name__ + ': ' + str(error), orders_enabled=False,
                            production_eligible=False, broker_authenticated=False)
            save_state(RUNTIME / 'status.json', previous)
            raise
        print({k: result[k] for k in ['checked_at_utc', 'state', 'new_model_fills', 'orders_enabled']}, flush=True)


if __name__ == '__main__':
    main()
