"""Behavior tests for funding chronology, bounded retries and split continuity."""
from decimal import Decimal, localcontext
from . import engine


def fixture(monkeypatch, split=False, gap=False):
    cal = engine.calendar().loc['2022-12-30':'2023-01-10'].copy()
    monkeypatch.setattr(engine, 'calendar', lambda: cal)
    days = [str(x.date()) for x in cal.index]
    prices = {s: {} for s in ['A', 'B']}
    for s in prices:
        for day in days:
            price = '5' if split and s == 'B' and day >= '2023-01-05' else ('11' if gap and s == 'B' and day >= '2023-01-09' else '10')
            prices[s][day] = dict.fromkeys(['open', 'high', 'low', 'close'], price) | {'volume': '100000000'}
    decisions = {day: {'allocations': {'test': {'weights': weights}}} for day, weights in [
        ('2022-12-30', {'A': '1', 'B': '0'}), ('2023-01-03', {'A': '0', 'B': '1'})]}
    actions = {'2023-01-05': [{'symbol': 'B', 'screen_kind': 'SPLIT', 'ratio': Decimal(2)}]} if split else {}
    return prices, actions, {}, {}, decisions, {'minimum_fee': '0', 'fee_bps': '0', 'slippage_bps': '0'}


def test_sale_proceeds_do_not_fund_buys_before_settlement(monkeypatch):
    args = fixture(monkeypatch)
    with localcontext() as ctx:
        ctx.prec = 40
        retry = engine.execute('test', 'zero', *args, execution_mode='settlement_completion')
        day = engine.execute('test', 'zero', *args)
    assert retry['summary']['full_window'] and day['summary']['full_window']
    b_fills = [f for f in retry['fills'] if f['symbol'] == 'B']
    assert [(f['date'], f['quantity']) for f in b_fills] == [('2023-01-09', 10000)]
    assert not [f for f in day['fills'] if f['symbol'] == 'B']
    assert all(Decimal(r['equity']) == 100000 and Decimal(r['cash']) >= 0 for r in retry['curve'])


def test_split_adjusts_original_deferred_quantity(monkeypatch):
    args = fixture(monkeypatch, split=True)
    result = engine.execute('test', 'zero', *args, execution_mode='settlement_completion')
    assert result['summary']['full_window']
    assert result['curve'][-1]['positions'] == {'B': 20000}
    assert Decimal(result['curve'][-1]['equity']) == 100000


def test_price_gap_scales_completion_once_without_borrowing(monkeypatch):
    args = fixture(monkeypatch, gap=True)
    result = engine.execute('test', 'zero', *args, execution_mode='settlement_completion')
    assert result['summary']['full_window']
    assert result['curve'][-1]['positions'] == {'B': 9090}
    assert Decimal(result['curve'][-1]['cash']) == 10
    assert len([e for e in result['events'] if e['kind'] == 'completion_attempt']) == 1
    assert all(f['date'] != '2023-01-10' for f in result['fills'])
