"""A merger claim must add to, and later leave intact, directly held child shares."""
from decimal import Decimal
from . import screen


def test_merger_claim_and_direct_child_position_do_not_overwrite(monkeypatch):
    cal = screen.calendar().loc['2022-12-30':'2023-01-10'].copy()
    monkeypatch.setattr(screen, 'calendar', lambda: cal)
    days = [str(t.date()) for t in cal.index]
    prices = {s: {day: {'open': '10', 'high': '10', 'low': '10', 'close': '10', 'volume': '100000000'} for day in days} for s in ['OLD', 'CVX']}
    decisions = {'2022-12-30': {'allocations': {'test': {'weights': {'OLD': '.5', 'CVX': '.5'}}}}}
    action = {'symbol': 'OLD', 'screen_kind': 'MODELED_STOCK_MERGER',
        'consideration': {'stock': {'symbol_at_event': 'CVX', 'shares_per_old_share': '1.025'}}}
    result = screen.execute('test', 'zero', prices, {'2023-01-04': [action]}, {}, {}, decisions,
        {'fee_bps': '0', 'slippage_bps': '0', 'minimum_fee': '0'})
    assert result['summary']['full_window']
    by_day = {r['date']: r for r in result['curve']}
    assert by_day['2023-01-04']['positions'] == {'CVX': 5000}
    assert Decimal(by_day['2023-01-04']['distribution_claims']['CVX']) == 5125
    assert Decimal(by_day['2023-01-04']['marked_values']['CVX']) == 101250
    assert by_day['2023-01-05']['positions'] == {'CVX': 5000}
    assert not by_day['2023-01-05']['distribution_claims']
    assert Decimal(by_day['2023-01-05']['cash']) == 0
    assert Decimal(by_day['2023-01-05']['receivables']) == 51250
    assert Decimal(by_day['2023-01-09']['cash']) == 51250
    assert Decimal(by_day['2023-01-10']['equity']) == 101250
