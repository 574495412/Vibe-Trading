from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import importlib.util
import json

import numpy as np
import pandas as pd
import pytest

from src.trading.hk_horizon_signal import scores, SignalEngine, STRATEGY
from src.trading.longbridge_hk_paper import target_from_bundle


def test_native_factor_and_target_parity_with_frozen_research():
    root = Path(__file__).resolve().parents[2]
    research = root/'agent/research/hk_bonus_horizon_rd_20261107_v4'
    if not research.exists():
        pytest.skip('Local sealed research fixture unavailable')
    cohort = json.loads((research/'protocol.json').read_text())['cohorts']['expanded50']
    tri = pd.read_csv(root/'agent/research/hk_expansion_rd_20261107_v2/inputs_v3/total_return.csv', index_col=0, parse_dates=True)
    factor, states = scores(tri[cohort], tri['2800.HK'])
    frames = {s: pd.read_csv(research/'inputs'/f'{s}.csv', index_col=0, parse_dates=True) for s in cohort}
    stored = pd.DataFrame({s: f.score_tilt for s, f in frames.items()})
    pd.testing.assert_frame_equal(factor, stored, check_freq=False, check_names=False, atol=1e-12, rtol=1e-12)
    spec = importlib.util.spec_from_file_location('frozen_hk_signal', research/'signal_engine.py')
    frozen = importlib.util.module_from_spec(spec); spec.loader.exec_module(frozen)
    frozen.SCORE_FIELD = 'score_tilt'
    expected = frozen.SignalEngine().generate_target_panel(frames)
    pd.testing.assert_frame_equal(SignalEngine().generate_target_panel(frames), expected)
    # Later information cannot change earlier scores, states or weights.
    cut = len(tri)//2
    changed = tri.copy(); changed.iloc[cut:] *= np.linspace(.1, 10, len(tri)-cut)[:, None]
    changed_score, changed_states = scores(changed[cohort], changed['2800.HK'])
    pd.testing.assert_frame_equal(changed_score.iloc[:cut], factor.iloc[:cut])
    pd.testing.assert_series_equal(changed_states.iloc[:cut], states.iloc[:cut])


def test_top5_retains_unaffordable_lot_budget_and_caps_volume(tmp_path):
    day = '2026-11-06'
    symbols = [f'{i:04d}.HK' for i in range(1, 6)]
    b = {'forecast_sealed': True, 'top_k': 5, 'day': day, 'path': str(tmp_path/'input'),
         'source_sha256': 'sealed', 'weights': dict.fromkeys(symbols, .16),
         'bars': {s: {day: {'close': 100 if i == 0 else 5, 'volume': 700000}} for i, s in enumerate(symbols)}}
    target = target_from_bundle(b, D(100000), {f'{i}.HK': 1000 for i in range(1, 6)},
                                '2026-11-09', datetime.now(timezone.utc))
    assert target['quantities']['1.HK'] == '0'
    assert target['quantities']['2.HK'] == '3000'
    assert all(D(q) == 0 for q in target['capacity'].values())
    b['weights']['0001.HK'] = .2
    with pytest.raises(ValueError, match='GROSS_CHANGED'):
        target_from_bundle(b, D(100000), {}, '2026-11-09', datetime.now(timezone.utc))


def test_horizon_switch_preserves_ledger_and_restarts_before_open(tmp_path, monkeypatch):
    import src.trading.longbridge_hk_paper as module
    from src.trading.longbridge_paper_runtime import save
    from types import SimpleNamespace
    now = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)
    class Clock:
        @staticmethod
        def now(tz): return now
        fromisoformat = datetime.fromisoformat
    monkeypatch.setattr(module, 'datetime', Clock)
    source = tmp_path/'observation'; source.write_text('sealed observation')
    b = {'day': '2026-11-06', 'state': 'risk', 'known_at': now.isoformat(), 'forecast_sealed': True, 'path': str(source),
         'source_sha256': module.digest(source), 'weights': dict.fromkeys(['0005.HK', '3988.HK', '0001.HK'], .8/3),
         'bars': {s: {'2026-11-06': {'close': 6., 'volume': 10000000}} for s in ['0005.HK', '3988.HK', '0001.HK']}}
    monkeypatch.setattr('src.trading.hk_horizon_inputs.capture', lambda *args: b)
    lots = {'5.HK': 400, '3988.HK': 1000, '1.HK': 500}
    save(tmp_path/'execution_release.json', {'real_orders_enabled': False, 'paper_execution_enabled': True,
        'capital_hkd': '100000', 'source_hashes': {}, 'history_hashes': {}, 'board_lots': lots,
        'authorized_at_utc': '2026-11-07T11:00:00+00:00', 'strategy': STRATEGY,
        'horizon_anchor_session': '2026-11-09', 'initial_decision_session': '2026-11-05', 'initial_execution_session': '2026-11-06'})
    ledger = {'capital_hkd': '100000', 'created_at_utc': '2026-11-06T06:00:00+00:00',
              'orders': {}, 'targets': {'2026-11-05': {'execution_session': '2026-11-06'}}, 'peak_nav': '100000'}
    (tmp_path/'orders').mkdir()
    old_order = {'order_id': 'owned-old-order', 'symbol': '3988.HK', 'side': 'Buy', 'quantity': '4000', 'price': '6',
        'execution_session': '2026-11-06', 'detail': {'executed_quantity': '4000', 'executed_price': '6',
        'charge_total': '50', 'charge_currency': 'HKD', 'status': 'OrderStatus.Filled'}, 'fills': [{'quantity': '4000'}]}
    save(tmp_path/'orders'/'old_buy.json', old_order)
    save(tmp_path/'strategy_ledger.json', ledger)
    class Engine:
        def __init__(self, *args, **kwargs):
            self.trade = SimpleNamespace(today_orders=lambda: [], cash_flow=lambda **kwargs: [])
            self.quote = SimpleNamespace(static_info=lambda symbols: [SimpleNamespace(symbol=s, currency='HKD', lot_size=lots[s]) for s in symbols],
                quote=lambda symbols: [SimpleNamespace(symbol=s, last_done=D(6)) for s in symbols])
        def positions(self): return {'3690.HK': {'quantity': '900'}, '3988.HK': {'quantity': '4000'}}
        def reconcile(self, name): return old_order
        def submit(self, *args, **kwargs): pytest.fail('Weekend must never submit')
    monkeypatch.setattr(module, 'PaperExecution', Engine)
    first = module.step('unused', tmp_path); second = module.step('unused', tmp_path)
    assert first['state'] == second['state'] == 'HK_TARGET_READY_WAIT_OPEN'
    assert first['strategy_orders'] == 1 and first['strategy_positions']['3988.HK'] == '4000'
    assert D(first['strategy_cash_hkd']) == D(75950)
    stored = json.loads((tmp_path/'strategy_ledger.json').read_text())
    assert len(stored['targets']) == 2 and stored['created_at_utc'] == ledger['created_at_utc']
    assert stored['targets']['horizon_2026-11-06']['execution_session'] == '2026-11-09'


def test_hk_http_quote_adapter_keeps_server_paper_guard(monkeypatch, tmp_path):
    from types import SimpleNamespace
    import src.trading.longbridge_hk_execution as module
    captured = []
    api = SimpleNamespace(Config=SimpleNamespace(from_apikey=lambda **kwargs: captured.append(kwargs) or kwargs),
        QuoteTransport=SimpleNamespace(Http='http'), QuoteContext=lambda cfg: cfg)
    monkeypatch.setattr(module.PaperExecution, '__init__', lambda self, *args, **kw: setattr(self, 'api', api))
    monkeypatch.setattr(module, 'private_values', lambda *args: dict.fromkeys(
        ['LONGBRIDGE_APP_KEY', 'LONGBRIDGE_APP_SECRET', 'LONGBRIDGE_ACCESS_TOKEN'], 'private'))
    module.HKPaperExecution('unused', tmp_path, hk_board_lots={'3988.HK': 1000})
    assert captured[0]['enable_papertrading'] is True
    assert captured[0]['quote_transport'] == 'http'
    assert captured[0]['http_url'] == 'https://openapi.longbridge.com'


def test_horizon_switch_trades_only_owned_delta_and_retains_t2_sale_cash(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import src.trading.longbridge_hk_paper as module
    from src.trading.longbridge_paper_runtime import save
    clock = [datetime(2026, 11, 7, 12, tzinfo=timezone.utc)]
    class Clock:
        @staticmethod
        def now(tz): return clock[0]
        fromisoformat = datetime.fromisoformat
    monkeypatch.setattr(module, 'datetime', Clock)
    symbols = ['0002.HK', '0006.HK', '0941.HK', '1038.HK', '3328.HK']
    lots = {module.broker_symbol(s): 1000 for s in symbols+['3988.HK']}
    source = tmp_path/'input'; source.write_text('native target')
    prices = {s: D(100) for s in lots}; prices.update({'3328.HK': D(5), '3988.HK': D(6)})
    b = {'day': '2026-11-06', 'known_at': clock[0].isoformat(), 'state': 'risk', 'top_k': 5,
        'forecast_sealed': True, 'path': str(source), 'source_sha256': module.digest(source),
        'weights': dict.fromkeys(symbols, .16), 'bars': {s: {'2026-11-06': {'close': float(prices[module.broker_symbol(s)]),
        'volume': 10000000}} for s in symbols+['3988.HK']}}
    monkeypatch.setattr('src.trading.hk_horizon_inputs.capture', lambda *args: b)
    save(tmp_path/'execution_release.json', {'real_orders_enabled': False, 'paper_execution_enabled': True,
        'capital_hkd': '100000', 'source_hashes': {}, 'history_hashes': {}, 'board_lots': lots,
        'authorized_at_utc': '2026-11-07T11:00:00+00:00', 'strategy': STRATEGY,
        'horizon_anchor_session': '2026-11-09', 'initial_decision_session': '2026-11-05', 'initial_execution_session': '2026-11-06'})
    order_dir = tmp_path/'orders'; order_dir.mkdir()
    def entry(symbol, side, qty, session, name, fee=30):
        return {'order_id': name, 'symbol': symbol, 'side': side, 'quantity': str(qty), 'price': str(prices[symbol]),
            'execution_session': session, 'detail': {'executed_quantity': str(qty), 'executed_price': str(prices[symbol]),
            'charge_total': str(fee), 'charge_currency': 'HKD', 'status': 'OrderStatus.Filled'}, 'fills': [{'quantity': str(qty)}]}
    save(order_dir/'old_buy.json', entry('3988.HK', 'Buy', 4000, '2026-11-06', 'old', fee=50))
    save(tmp_path/'strategy_ledger.json', {'capital_hkd': '100000', 'created_at_utc': '2026-11-06T06:00:00+00:00',
        'orders': {}, 'targets': {'2026-11-05': {'execution_session': '2026-11-06'}}, 'peak_nav': '100000'})
    holdings = {'3988.HK': 4000, '3690.HK': 900}; submitted = []
    class Engine:
        def __init__(self, *args, **kwargs):
            self.trade = SimpleNamespace(today_orders=lambda: [], cash_flow=lambda **kwargs: [])
            self.quote = SimpleNamespace(static_info=lambda ss: [SimpleNamespace(symbol=s, currency='HKD', lot_size=lots[s]) for s in ss],
                quote=lambda ss: [SimpleNamespace(symbol=s, last_done=prices[s], timestamp=clock[0], volume=1000000) for s in ss],
                depth=lambda s: SimpleNamespace(asks=[SimpleNamespace(price=prices[s])], bids=[SimpleNamespace(price=prices[s])]))
        def positions(self): return {s: {'quantity': str(q)} for s, q in holdings.items()}
        def reconcile(self, name): return json.loads((order_dir/(name+'.json')).read_text())
        def submit(self, name, symbol, side, quantity, budget, **kwargs):
            assert symbol in {'3988.HK', '3328.HK'} and budget <= 100000
            assert quantity <= 10000 and quantity % lots[symbol] == 0
            result = entry(symbol, side, quantity, kwargs['execution_session'], name)
            holdings[symbol] = holdings.get(symbol, 0)+(int(quantity) if side == 'Buy' else -int(quantity))
            submitted.append((symbol, side, quantity)); save(order_dir/(name+'.json'), result)
            return result
    monkeypatch.setattr(module, 'PaperExecution', Engine)
    assert module.step('unused', tmp_path)['state'] == 'HK_TARGET_READY_WAIT_OPEN'
    clock[0] = datetime(2026, 11, 9, 1, 31, tzinfo=timezone.utc)
    result = module.step('unused', tmp_path)
    assert result['state'] == 'HK_TARGET_FILLED_OBSERVING'
    assert submitted == [('3988.HK', 'Sell', D(4000)), ('3328.HK', 'Buy', D(3000))]
    assert D(result['strategy_cash_hkd']) == 60920 and D(result['strategy_cash_hkd']) < 75950
    assert holdings['3690.HK'] == 900 and holdings['3988.HK'] == 0
    again = module.step('unused', tmp_path)
    assert len(submitted) == 2 and again['strategy_positions'] == result['strategy_positions']
