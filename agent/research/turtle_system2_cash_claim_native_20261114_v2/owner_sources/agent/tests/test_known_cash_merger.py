"""Known principal vs buying power, evidence clocks and legacy default parity."""
from copy import deepcopy
import json
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def event(**overrides):
    return {'symbol': 'A.US', 'kind': 'merger', 'date': '2025-08-28', 'legal_date': '2025-08-28',
        'last_trade_date': '2025-08-27', 'amount': 63.5, 'source': 'official-completion-fixture',
        'completion_source': 'official-completion-fixture', 'cash_amount_source': 'official-terms-fixture',
        'us_known_cash_merger_contract': True, 'cash_entitlement_id': 'A-20250828-cash',
        'cash_currency': 'USD', 'completion_confirmed': True, 'payment_status': 'unconfirmed', 'pay_date': None,
        'completion_available_at': '2025-08-28T12:00:00+00:00', 'availability_source': 'published-clock-fixture',
        'availability_model': 'explicit-fixture-model, not historical-vintage certification', **overrides}


def make(e, claim='zero', **kwargs):
    return GlobalEquityEngine({'us_cash_account': True, 'us_whole_shares': True, 'interval': '1D',
        'us_settlement_dates': [str(d.date()) for d in pd.bdate_range('2025-08-01', '2025-10-01')],
        'us_unknown_cash_claim_value': claim, 'us_corporate_actions': [e], **kwargs}, market='us')


@pytest.mark.parametrize('policy', ['zero', 'gross'])
def test_known_principal_preserved_but_never_spendable_without_receipt(policy):
    engine = make(event(), policy); engine.capital = 100
    engine.positions['A.US'] = Position('A.US', 1, 60, pd.Timestamp('2025-08-01'), 19)
    ts = pd.Timestamp('2025-08-28'); engine.before_rebalance_bar(ts, {}, [])
    assert 'A.US' not in engine.positions and engine.capital == pytest.approx(100 + 1206.5)
    assert engine.available_cash(ts) == pytest.approx(100)
    assert engine.available_cash(pd.Timestamp('2030-01-01')) == pytest.approx(100)
    claim, = engine._known_cash_merger_claims
    assert claim['principal_amount'] == pytest.approx(1206.5) and claim['spendable_cash'] == 0
    assert not claim['payment_verified'] and not claim['historical_source_vintage_certified']
    assert not engine.fill_records and not engine.trades
    # Repeated hooks and an intact in-memory state copy are idempotent. This
    # does not claim that a production durable-restart interface exists.
    for value in [engine, deepcopy(engine)]:
        value.before_rebalance_bar(ts, {}, []); value.before_rebalance_bar(pd.Timestamp('2025-08-29'), {}, [])
        assert len(value._known_cash_merger_claims) == len(value._cash_receivables) == 1
        assert value.capital == pytest.approx(1306.5)


@pytest.mark.parametrize('change', [
    {'amount': 0}, {'amount': True}, {'amount': float('nan')}, {'amount': float('inf')},
    {'source': ''}, {'completion_source': ''}, {'cash_amount_source': ''}, {'cash_entitlement_id': ''},
    {'completion_confirmed': False}, {'cash_currency': 'HKD'}, {'payment_status': 'paid'}, {'pay_date': '2025-08-29'},
    {'child': 'B.US'}, {'contingent_right': {'units': 1}}, {'us_known_cash_merger_contract': 'true'},
    {'completion_available_at': '2025-08-28'}, {'completion_available_at': '2025-08-28T14:00:00Z'},
    {'completion_available_at': '2025-08-27T12:00:00Z'}, {'availability_model': ''}, {'availability_source': ''},
    {'last_trade_date': '2025-08-28'}, {'legal_date': '2025-08-29'},
])
def test_incomplete_or_conflicting_evidence_fails_closed(change):
    with pytest.raises(ValueError): make(event(**change))


def test_after_close_completion_is_admitted_only_at_later_session():
    make(event(legal_date='2025-08-27', completion_available_at='2025-08-27T21:00:00Z'))
    with pytest.raises(ValueError): make(event(completion_available_at='2025-08-28T21:00:00Z'))


def test_no_cash_mode_minute_mode_or_duplicate_records_cannot_bypass_contract():
    with pytest.raises(ValueError): make(event(), us_cash_account=False)
    with pytest.raises(ValueError): make(event(), interval='1m')
    with pytest.raises(ValueError): make(event(), us_corporate_actions=[event(), event(cash_entitlement_id='another-id')])
    with pytest.raises(ValueError): make(event(), us_corporate_actions=[event(), event(symbol='B.US')])


def test_unheld_parent_creates_no_claim_and_inconsistent_partial_restore_fails():
    e = make(event()); ts = pd.Timestamp('2025-08-28'); e.before_rebalance_bar(ts, {}, [])
    assert not e._known_cash_merger_claims and not e._cash_receivables
    e = make(event()); parent = Position('A.US', 1, 60, pd.Timestamp('2025-08-01'), 19)
    e.positions['A.US'] = parent; e.before_rebalance_bar(ts, {}, []); before = e.capital
    e._event_cursor = 0; e.positions['A.US'] = parent
    with pytest.raises(ValueError, match='already credited'): e.before_rebalance_bar(ts, {}, [])
    assert e.capital == before


def test_default_off_keeps_legacy_unknown_date_valuation_switch():
    for policy, expected in [('gross', 1206.5), ('zero', 0.)]:
        simple = {'symbol': 'A.US', 'date': '2025-08-28', 'kind': 'merger', 'amount': 63.5, 'source': 'legacy-fixture'}
        for e in [simple, {**simple, 'us_known_cash_merger_contract': False}]:
            engine = make(e, policy); engine.capital = 0
            engine.positions['A.US'] = Position('A.US', 1, 60, pd.Timestamp('2025-08-01'), 19)
            engine.before_rebalance_bar(pd.Timestamp('2025-08-28'), {}, [])
            assert engine.capital == expected and engine.available_cash(pd.Timestamp('2025-08-28')) == 0
            assert not engine._known_cash_merger_claims


@pytest.mark.parametrize('policy', ['gross', 'zero'])
def test_native_account_cannot_reinvest_or_terminally_release_unpaid_principal(policy):
    dates = pd.bdate_range('2025-08-20', '2025-09-03')
    parent = pd.DataFrame({'open': 50., 'high': 50., 'low': 50., 'close': 50., 'volume': 1000000.}, index=dates[dates < '2025-08-28'])
    other = pd.DataFrame({'open': 25., 'high': 25., 'low': 25., 'close': 25., 'volume': 1000000.}, index=dates)
    engine = make(event(), policy, initial_cash=1000., us_commission=0., us_minimum_fee=0., slippage_us=0.,
                  position_adjustment='rebalance', rebalance_mask=[str(x.date()) for x in dates])
    targets = pd.DataFrame({'A.US': (dates < '2025-08-28').astype(float),
                            'B.US': (dates >= '2025-08-28').astype(float)}, index=dates)
    engine._execute_bars(dates, {'A.US': parent, 'B.US': other},
        pd.DataFrame({'A.US': parent.close, 'B.US': other.close}), targets, ['A.US', 'B.US'])
    assert len(engine.fill_records) == 1 and engine.fill_records[0].symbol == 'A.US'
    assert engine.fill_records[0].signed_quantity == 20
    assert not engine.positions and not engine.trades
    assert engine.equity_snapshots[-1].equity == pytest.approx(1270.)
    assert engine.capital == pytest.approx(1270.) and engine.available_cash(dates[-1]) == pytest.approx(0.)
    assert engine._cash_receivables[0]['date'] is None
