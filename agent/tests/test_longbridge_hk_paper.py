from datetime import datetime, timezone
from decimal import Decimal as D
import json
from types import SimpleNamespace

import pytest

from src.trading.longbridge_hk_paper import account, target_from_bundle, step
from src.trading.longbridge_paper_runtime import save
from research.cross_market_promotion_20261104.market_inputs import schedule


def bundle(source):
    import hashlib
    source.write_text('frozen native observation')
    return {'day': '2026-11-05', 'forecast_sealed': True, 'path': str(source),
            'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'weights': {s: .8/3 for s in ('0005.HK', '3988.HK', '0001.HK')},
            'bars': {s: {'2026-11-05': {'close': p, 'volume': 10000000}} for s, p in [('0005.HK', 141.1), ('3988.HK', 6.09), ('0001.HK', 71.25)]}}


def test_hk_lot_rounding_retains_cash_instead_of_concentrating(tmp_path):
    target = target_from_bundle(bundle(tmp_path/'source'), D(100000), {'5.HK': 400, '3988.HK': 1000, '1.HK': 500}, '2026-11-06', datetime.now(timezone.utc), True)
    assert target['quantities'] == {'5.HK': '0', '3988.HK': '4000', '1.HK': '0'}


def order(side, qty, price, fee=30):
    return {'symbol': '3988.HK', 'side': side, 'quantity': str(qty), 'price': str(price), 'execution_session': '2026-11-06',
            'detail': {'executed_quantity': str(qty), 'executed_price': str(price), 'charge_total': str(fee), 'charge_currency': 'HKD', 'status': 'OrderStatus.Filled'},
            'fills': [{'quantity': str(qty)}]}


def test_hk_sale_cash_waits_two_sessions_and_reconcile_requires_fills():
    cal = schedule('HK', '2026-11-01', '2026-12-01')
    orders = {'buy': order('Buy', 4000, 6), 'sell': order('Sell', 1000, 7)}
    a = account(orders, cal, datetime(2026, 11, 9, 9, tzinfo=timezone.utc), ['3988.HK'])
    assert a[0] == 75970 and a[2] == 6970 and a[3]['3988.HK'] == 3000
    b = account(orders, cal, datetime(2026, 11, 10, 9, tzinfo=timezone.utc), ['3988.HK'])
    assert b[0] == 82940 and b[2] == 0
    orders['buy']['fills'] = []
    with pytest.raises(ValueError, match='FILL_DETAIL'):
        account(orders, cal, datetime.now(timezone.utc), ['3988.HK'])


def test_hk_initial_dispatch_restarts_without_duplicates_or_touching_meituan(tmp_path, monkeypatch):
    import src.trading.longbridge_hk_paper as module
    current = datetime(2026, 11, 6, 6, 15, tzinfo=timezone.utc)
    class Clock:
        @staticmethod
        def now(tz):
            return current
        fromisoformat = datetime.fromisoformat
    monkeypatch.setattr(module, 'datetime', Clock)
    source = bundle(tmp_path/'observation')
    monkeypatch.setattr('research.cross_market_promotion_20261104.market_inputs.latest_hk', lambda: source)
    lots = {'5.HK': 400, '3988.HK': 1000, '1.HK': 500}
    save(tmp_path/'execution_release.json', {'real_orders_enabled': False, 'paper_execution_enabled': True, 'capital_hkd': '100000',
         'source_hashes': {}, 'authorized_at_utc': '2026-11-06T06:00:00+00:00', 'board_lots': lots,
         'initial_execution_session': '2026-11-06', 'initial_decision_session': '2026-11-05'})
    holdings = {'3690.HK': {'quantity': '900', 'available_quantity': '900'}}
    submitted = []
    prices = {'5.HK': D('138.3'), '3988.HK': D('6.15'), '1.HK': D('70.4')}
    class Engine:
        def __init__(self, credentials, root, hk_board_lots):
            self.root = root
            root.mkdir(exist_ok=True)
            self.trade = SimpleNamespace(today_orders=lambda: [], cash_flow=lambda **kw: [])
            self.quote = SimpleNamespace(
                static_info=lambda symbols: [SimpleNamespace(symbol=s, currency='HKD', lot_size=lots[s]) for s in symbols],
                quote=lambda symbols: [SimpleNamespace(symbol=s, last_done=prices[s], timestamp=current, volume=1000000) for s in symbols],
                depth=lambda s: SimpleNamespace(asks=[SimpleNamespace(price=prices[s])], bids=[SimpleNamespace(price=prices[s])]))
        def positions(self):
            return holdings
        def reconcile(self, name):
            return json.loads((self.root/(name+'.json')).read_text())
        def submit(self, name, symbol, side, quantity, budget, **kwargs):
            assert symbol == '3988.HK' and quantity == 4000 and side == 'Buy' and budget <= 100000
            submitted.append(name)
            entry = order(side, quantity, kwargs['limit_price'])
            entry['order_id'] = name
            save(self.root/(name+'.json'), entry)
            holdings[symbol] = {'quantity': str(quantity), 'available_quantity': str(quantity)}
            return entry
    monkeypatch.setattr(module, 'PaperExecution', Engine)
    result = step('unused', tmp_path)
    assert result['strategy_orders'] == 1 and result['strategy_cash_hkd'] == '75370.00'
    assert result['state'] == 'HK_TARGET_FILLED_OBSERVING' and result['strategy_open_orders'] == 0
    assert holdings['3690.HK']['quantity'] == '900'
    again = step('unused', tmp_path)
    assert len(submitted) == 1 and again['strategy_positions'] == result['strategy_positions']
    holdings['5.HK'] = {'quantity': '400', 'available_quantity': '400'}
    with pytest.raises(ValueError, match='UNOWNED'):
        step('unused', tmp_path)
