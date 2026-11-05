from . import screen


def test_held_security_stops_at_halt_despite_available_numeric_quotes(monkeypatch):
    cal = screen.calendar().loc['2022-12-30':'2023-01-06'].copy()
    monkeypatch.setattr(screen, 'calendar', lambda: cal)
    days = [str(d.date()) for d in cal.index]
    prices = {'A': {day: {k: '10' for k in ['open', 'high', 'low', 'close']} | {'volume': '1000000'} for day in days}}
    decisions = {'2022-12-30': {'allocations': {'test': {'weights': {'A': '1'}}}}}
    actions = {'2023-01-04': [{'symbol': 'A', 'screen_kind': 'UNSUPPORTED_EXCHANGE_SUSPENSION'}]}
    result = screen.execute('test', 'zero', prices, actions, {}, {}, decisions,
                            {'fee_bps': '0', 'slippage_bps': '0', 'minimum_fee': '0'})
    assert not result['summary']['full_window']
    assert result['summary']['last_complete_session'] == '2023-01-03'
    assert 'UNSUPPORTED_EXCHANGE_SUSPENSION' in result['summary']['failure']
    assert all(f['date'] < '2023-01-04' for f in result['fills'])


def test_unheld_halted_security_does_not_stop_cash_account(monkeypatch):
    cal = screen.calendar().loc['2022-12-30':'2023-01-06'].copy()
    monkeypatch.setattr(screen, 'calendar', lambda: cal)
    days = [str(d.date()) for d in cal.index]
    prices = {'A': {day: {k: '10' for k in ['open', 'high', 'low', 'close']} | {'volume': '1000000'} for day in days}}
    decisions = {'2022-12-30': {'allocations': {'test': {'weights': {'A': '0'}}}}}
    result = screen.execute('test', 'zero', prices,
        {'2023-01-04': [{'symbol': 'A', 'screen_kind': 'UNSUPPORTED_EXCHANGE_SUSPENSION'}]}, {}, {}, decisions,
        {'fee_bps': '0', 'slippage_bps': '0', 'minimum_fee': '0'})
    assert result['summary']['full_window']
    assert not result['fills']
