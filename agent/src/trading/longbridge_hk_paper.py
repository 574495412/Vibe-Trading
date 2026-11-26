"""Broker-paper HK risk-momentum account using native frozen observations.

One explicitly authorized intraday initial entry, then month-end targets.
No borrowing, no account-wide position ownership, no ambiguous-order retries.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

import pandas as pd

from .longbridge_paper_execution import TERMINAL
from .longbridge_hk_execution import HKPaperExecution as PaperExecution
from .longbridge_paper_runtime import save, safe_error, stamp

D = Decimal
HK = ZoneInfo('Asia/Hong_Kong')


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def broker_symbol(symbol):
    return str(int(symbol.split('.')[0])) + '.HK'


def account(orders, calendar, now, symbols, capital='100000'):
    cash, reserved, unsettled = D(capital), D(0), D(0)
    positions = {s: D(0) for s in symbols}
    for entry in orders.values():
        detail = entry['detail']
        quantity = D(detail['executed_quantity'])
        fills = sum((D(f['quantity']) for f in entry.get('fills', [])), D(0))
        if quantity != fills:
            raise ValueError('BROKER_FILL_DETAIL_NOT_YET_RECONCILED')
        price = D(detail['executed_price']) if quantity else D(0)
        fee = D(detail['charge_total'])
        if fee and detail['charge_currency'] != 'HKD':
            raise ValueError('NON_HKD_FEE_REQUIRES_RECONCILIATION')
        symbol = entry['symbol']
        if entry['side'] == 'Buy':
            cash -= quantity * price + fee
            positions[symbol] += quantity
            if detail['status'].split('.')[-1] not in TERMINAL:
                remaining = D(entry['quantity']) - quantity
                reserved += remaining * D(entry['price']) + max(D(30), remaining * D(entry['price']) * D('.006'))
        else:
            positions[symbol] -= quantity
            session = pd.Timestamp(entry['execution_session'])
            later = calendar.loc[calendar.index > session]
            settlement_close = later.iloc[1]['close'].to_pydatetime()
            proceeds = quantity * price - fee
            if now >= settlement_close:
                cash += proceeds
            else:
                unsettled += proceeds
    if cash < 0 or reserved > cash or any(q < 0 for q in positions.values()):
        raise ValueError('HK_ISOLATED_CAPITAL_OR_OWNERSHIP_BREACH')
    return cash, reserved, unsettled, positions


def target_from_bundle(bundle, nav, lots, execution_session, now, initial=False):
    if not bundle['forecast_sealed'] or len(bundle['weights']) != bundle.get('top_k', 3):
        raise ValueError('HK_NATIVE_SIGNAL_NOT_READY')
    if abs(sum(D(str(x)) for x in bundle['weights'].values()) - D('.8')) > D('.000001'):
        raise ValueError('HK_FROZEN_GROSS_CHANGED')
    quantities, prices, capacity = {}, {}, {}
    for original, weight in bundle['weights'].items():
        symbol = broker_symbol(original)
        bar = bundle['bars'][original][bundle['day']]
        price, lot = D(str(bar['close'])), D(lots[symbol])
        if price <= 0 or D(str(bar['volume'])) <= 0:
            raise ValueError('HK_INVALID_COMPLETED_BAR')
        quantities[symbol] = str((nav * D(str(weight)) / price / lot).to_integral_value(rounding=ROUND_DOWN) * lot)
        prices[symbol] = str(price)
        capacity[symbol] = str((D(str(bar['volume'])) * D('.001') / lot).to_integral_value(rounding=ROUND_DOWN) * lot)
    return {'created_at_utc': now.isoformat(), 'decision_session': bundle['day'],
            'execution_session': execution_session, 'initial_entry': initial,
            'source_path': bundle['path'], 'source_sha256': bundle['source_sha256'],
            'quantities': quantities, 'decision_prices': prices, 'capacity': capacity,
            'weights': bundle['weights']}


def step(credentials, root):
    from research.cross_market_promotion_20261104.market_inputs import latest_hk, schedule

    root = Path(root)
    now = datetime.now(timezone.utc)
    release = read(root / 'execution_release.json')
    if release['real_orders_enabled'] is not False or release['paper_execution_enabled'] is not True or release['capital_hkd'] != '100000':
        raise ValueError('INVALID_HK_PAPER_RELEASE')
    if any(digest(path) != expected for path, expected in release['source_hashes'].items()):
        raise ValueError('HK_RELEASE_SOURCE_CHANGED')
    if now < datetime.fromisoformat(release['authorized_at_utc']):
        raise ValueError('FUTURE_HK_AUTHORIZATION')
    lots = release['board_lots']
    calendar = schedule('HK', '2026-09-01', '2027-12-31')
    if now >= calendar.iloc[-3]['close'].to_pydatetime():
        raise ValueError('HK_CALENDAR_RENEWAL_REQUIRED')
    engine = PaperExecution(credentials, root / 'orders', hk_board_lots=lots)
    path = root / 'strategy_ledger.json'
    ledger = read(path) if path.exists() else {'capital_hkd': '100000', 'created_at_utc': stamp(), 'orders': {}, 'targets': {}, 'peak_nav': '100000'}
    if ledger['capital_hkd'] != '100000':
        raise ValueError('HK_CAPITAL_CHANGED')
    for order in sorted((root / 'orders').glob('*.json')):
        ledger['orders'][order.stem] = engine.reconcile(order.stem)
    cash, reserved, unsettled, owned = account(ledger['orders'], calendar, now, lots)
    broker_positions = engine.positions()
    if any(D(broker_positions.get(s, {}).get('quantity', '0')) != owned[s] for s in lots):
        raise ValueError('HK_UNOWNED_OR_UNRECONCILED_POSITION')
    ids = {e['order_id'] for e in ledger['orders'].values()}
    if any(o.symbol in lots and o.order_id not in ids and str(o.status).split('.')[-1] not in TERMINAL for o in engine.trade.today_orders()):
        raise ValueError('HK_UNOWNED_PENDING_ORDER')
    metadata = {s.symbol: s for s in engine.quote.static_info(list(lots))}
    if any(metadata[s].currency != 'HKD' or metadata[s].lot_size != lots[s] for s in lots):
        raise ValueError('HK_BROKER_BOARD_LOT_CHANGED')
    quotes = {q.symbol: q for q in engine.quote.quote(list(lots))}
    nav = cash + unsettled + sum(q * D(quotes[s].last_done) for s, q in owned.items())
    # Preserve unmodeled broker cash events instead of silently reinvesting them.
    for symbol, quantity in owned.items():
        if quantity:
            flows = engine.trade.cash_flow(start_at=datetime.fromisoformat(ledger['created_at_utc']), end_at=now, symbol=symbol, page=1, size=1000)
            if any(any(w in str(f.transaction_flow_name).lower() for w in ('dividend', 'interest', 'distribution', '股息', '利息', '派息')) for f in flows):
                raise ValueError('HK_CORPORATE_CASH_RECONCILIATION_REQUIRED')
    completed = calendar[calendar.close + pd.Timedelta(minutes=5) <= pd.Timestamp(now)].index[-1]
    following = calendar.loc[calendar.index > completed].index[0]
    horizon_mode = release.get('strategy') == 'hk_lowvol_riskadj_tilt_63'
    if horizon_mode:
        from .hk_horizon_inputs import capture
        for file, expected in release['history_hashes'].items():
            if digest(file) != expected:
                raise ValueError('HK_HORIZON_HISTORY_CHANGED')
        anchor = pd.Timestamp(release['horizon_anchor_session'])
        due = following >= anchor and (calendar.index.get_loc(following)-calendar.index.get_loc(anchor)) % 63 == 0
        # Capture once per due decision; observe/reconcile positions on other days.
        bundle = capture(root, release, str(completed.date()), calendar) if due else None
    else:
        due = following.month != completed.month
        bundle = latest_hk()
    fresh = bundle is not None and bundle['day'] == str(completed.date())
    initial_session = release['initial_execution_session']
    if not ledger['targets'] and not ledger['orders']:
        if not fresh or bundle['day'] != release['initial_decision_session']:
            raise ValueError('HK_INITIAL_SOURCE_STALE')
        if now >= calendar.loc[pd.Timestamp(initial_session), 'close'].to_pydatetime():
            raise ValueError('HK_INITIAL_ENTRY_WINDOW_MISSED')
        ledger['targets'][bundle['day']] = target_from_bundle(bundle, nav, lots, initial_session, now, initial=True)
        save(path, ledger)
    target_key = ('horizon_' if horizon_mode else '') + (bundle['day'] if bundle else '')
    if fresh and due and target_key not in ledger['targets']:
        if now < calendar.loc[following, 'open'].to_pydatetime():
            if horizon_mode and pd.Timestamp(bundle['known_at']) >= calendar.loc[following, 'open']:
                raise ValueError('HK_HORIZON_SIGNAL_MISSED_PREOPEN')
            target = target_from_bundle(bundle, nav, lots, str(following.date()), now)
            # Capacity also limits liquidation of members dropped from the Top 5.
            if horizon_mode:
                for original, bars in bundle['bars'].items():
                    symbol = broker_symbol(original)
                    if symbol in lots:
                        bar = bars[bundle['day']]; lot = D(lots[symbol])
                        target['capacity'][symbol] = str((D(str(bar['volume']))*D('.001')/lot).to_integral_value(rounding=ROUND_DOWN)*lot)
                        target['decision_prices'][symbol] = str(bar['close'])
                target['strategy'] = release['strategy']
                target['regime'] = bundle['state']
            ledger['targets'][target_key] = target
            save(path, ledger)
    state = 'HK_OBSERVING_WAIT_63_SESSIONS' if horizon_mode else 'HK_OBSERVING_WAIT_MONTH_END'
    for key, target in ledger['targets'].items():
        if horizon_mode and not key.startswith('horizon_'):
            continue
        session = target['execution_session']
        trading = calendar.loc[pd.Timestamp(session)]
        opening, closing = trading['open'].to_pydatetime(), trading['close'].to_pydatetime()
        if now < opening:
            state = 'HK_TARGET_READY_WAIT_OPEN'
            continue
        during_break = pd.notna(trading['break_start']) and trading['break_start'].to_pydatetime() <= now < trading['break_end'].to_pydatetime()
        cutoff = closing if target['initial_entry'] else opening + timedelta(minutes=5)
        if not opening <= now < cutoff or during_break:
            continue
        state = 'HK_EXECUTING_TARGET'
        if digest(target['source_path']) != target['source_sha256']:
            raise ValueError('HK_TARGET_SOURCE_CHANGED')
        for side in ('Sell', 'Buy'):
            for symbol in sorted(lots):
                name = session + '_' + side + '_' + symbol
                if name in ledger['orders']:
                    continue
                wanted = D(target['quantities'].get(symbol, '0')) - owned[symbol]
                if (side == 'Buy' and wanted <= 0) or (side == 'Sell' and wanted >= 0):
                    continue
                q = quotes[symbol]
                timestamp = q.timestamp if q.timestamp.tzinfo else q.timestamp.replace(tzinfo=HK)
                if abs((now - timestamp.astimezone(timezone.utc)).total_seconds()) > 90 or q.volume <= 0:
                    raise ValueError('HK_EXECUTION_QUOTE_STALE')
                reference = D(target['decision_prices'].get(symbol, str(q.last_done)))
                if not D('.5') <= D(q.last_done) / reference <= D('2'):
                    raise ValueError('HK_PRICE_UNIT_OR_ACTION_REVIEW')
                book = engine.quote.depth(symbol)
                price = book.asks[0].price if side == 'Buy' else book.bids[0].price
                if price is None or price <= 0:
                    raise ValueError('HK_NO_EXECUTABLE_BOOK')
                lot = D(lots[symbol])
                quantity = min(abs(wanted), D(target['capacity'].get(symbol, abs(wanted))))
                available = cash - reserved
                if side == 'Buy':
                    affordable = max(D(0), ((available - D(30)) / (D(price) * D('1.006')) / lot).to_integral_value(rounding=ROUND_DOWN) * lot)
                    quantity = min(quantity, affordable)
                if quantity < lot:
                    continue
                budget = available if side == 'Buy' else min(D(100000), quantity * D(price) * D('1.006') + 30)
                entry = engine.submit(name, symbol, side, quantity, budget, owned_quantity=owned[symbol], limit_price=price, execution_session=session)
                ledger['orders'][name] = entry
                save(path, ledger)
                cash, reserved, unsettled, owned = account(ledger['orders'], calendar, now, lots)
    open_orders = sum(e['detail']['status'].split('.')[-1] not in TERMINAL for e in ledger['orders'].values())
    latest_target = max(ledger['targets'].values(), key=lambda t: t['execution_session'])
    if state == 'HK_EXECUTING_TARGET' and not open_orders and all(owned[s] == D(latest_target['quantities'].get(s, '0')) for s in lots):
        state = 'HK_TARGET_FILLED_OBSERVING'
    nav = cash + unsettled + sum(q * D(quotes[s].last_done) for s, q in owned.items())
    peak = max(D(ledger['peak_nav']), nav)
    ledger.update(cash=str(cash), reserved=str(reserved), unsettled=str(unsettled), positions={s: str(q) for s, q in owned.items()}, peak_nav=str(peak), updated_at_utc=stamp())
    save(path, ledger)
    next_execution = next((str(d.date()) for d in calendar.index if d >= following and
        (not horizon_mode or (d >= anchor and (calendar.index.get_loc(d)-calendar.index.get_loc(anchor)) % 63 == 0))), None)
    return {'checked_at_utc': stamp(), 'state': state, 'authenticated_paper': True, 'real_orders_enabled': False,
            'capital_hkd': '100000', 'strategy_orders': len(ledger['orders']),
            'strategy_open_orders': open_orders,
            'strategy_positions': ledger['positions'], 'strategy_cash_hkd': str(cash),
            'targets': ledger['targets'], 'drawdown35_alert': 1 - nav / peak > D('.35'),
            'native_source_fresh': fresh, 'initial_execution_session': initial_session,
            'strategy': release.get('strategy', 'core_risk_adjusted_momentum_252_21'), 'rebalance_sessions': 63 if horizon_mode else 'MONTH_END',
            'indicative_nav_hkd': str(nav),
            'next_execution_session': next_execution,
            'performance_status': 'BROKER_FILLS_ONLY_CASH_EVENTS_REQUIRE_ATTRIBUTION'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--credentials', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.worker:
        try:
            result = step(args.credentials, args.root)
        except Exception as error:
            result = {'checked_at_utc': stamp(), 'state': 'HK_REVIEW_REQUIRED', 'real_orders_enabled': False, **safe_error(error)}
            if isinstance(error, ValueError):
                result['reason'] = str(error)
        print(json.dumps(result), flush=True)
        os._exit(0)
    with (args.root / 'service.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            try:
                command = [sys.executable, '-m', 'src.trading.longbridge_hk_paper', '--worker', '--credentials', str(args.credentials), '--root', str(args.root)]
                process = subprocess.run(command, capture_output=True, text=True, timeout=240)
                result = json.loads(process.stdout)
            except Exception as error:
                result = {'checked_at_utc': stamp(), 'state': 'HK_WORKER_FAILED', 'real_orders_enabled': False, **safe_error(error)}
            result['service_pid'] = os.getpid()
            save(args.root / 'status.json', result)
            print(json.dumps({k: result.get(k) for k in ('checked_at_utc', 'state', 'strategy_orders')}), flush=True)
            if args.once:
                break
            time.sleep(60)


if __name__ == '__main__':
    main()
