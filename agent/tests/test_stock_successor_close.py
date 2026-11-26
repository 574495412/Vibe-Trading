"""Intraday evidence must not deliver stock or buy power at the opening bell."""
import pandas as pd
import pytest

from backtest.engines.stock_successor import validate_stock_successor
from tests.test_stock_successor import DAY, event, holding, make, quotes


def close_event(**changes):
    return event(**{**dict(successor_processing_phase="close",
        completion_published_at="2025-08-28T12:48:00Z",
        completion_available_at="2025-08-28T13:48:00Z",
        stock_consideration_basis="non_election_default_1to1",
        stock_consideration_basis_source="fixture-Class-B-non-election"), **changes})


def close_engine(actions=None, **changes):
    return make(actions or [close_event()], **{**dict(
        position_adjustment="rebalance", rebalance_mask=["2025-08-27"]), **changes})


def test_intraday_completion_requires_close_phase_and_creates_no_open_rights():
    e = close_engine()
    e.capital = 10.
    e.positions = {"A.US":holding("A.US",13), "B.US":holding("B.US",7,38.)}
    e.before_rebalance_bar(DAY, quotes(), [])
    assert set(e.positions) == {"A.US", "B.US"}
    assert e.positions["A.US"].size == 13 and e.positions["B.US"].size == 7
    assert e.capital == e.available_cash(DAY) == 10.
    assert not e._stock_successor_entitlements and not e.fill_records
    assert not e._action_journal and not e._pending_child_sales
    e.after_rebalance_bar(DAY, quotes(), [])
    assert set(e.positions) == {"B.US"} and e.positions["B.US"].size == 20
    assert e.positions["B.US"].entry_price == pytest.approx((650+7*38)/20)
    assert e.capital == e.available_cash(DAY) == 10.
    assert not e.fill_records and not e._cash_receivables
    (right,) = e._stock_successor_entitlements
    assert right['successor_processing_phase'] == 'close'
    assert right['whole_child_quantity'] == 13 and right['cash_created'] == 0
    e.after_rebalance_bar(DAY, quotes(), [])
    assert len(e._stock_successor_entitlements) == 1
    e.before_rebalance_bar(pd.Timestamp('2025-08-29'), quotes(), [])
    assert len(e.fill_records) == 1 and e.fill_records[0].signed_quantity == -13
    assert e.positions['B.US'].size == 7
    assert e.available_cash(pd.Timestamp('2025-08-29')) == 10.
    assert e.available_cash(pd.Timestamp('2025-09-03')) == 530.
    with pytest.raises(ValueError, match='processing open'):
        make([close_event(successor_processing_phase='open')])


@pytest.mark.parametrize('changes',[
    {'successor_processing_phase':'midday'}, {'stock_consideration_basis':'cash_election'},
    {'stock_consideration_basis_source':''}, {'stock_consideration_basis_source':123},
    {'us_sourced_stock_successor_contract':False},
    {'completion_available_at':'2025-08-28T20:00:01Z', 'completion_published_at':'2025-08-28T19:00:01Z'},
])
def test_invalid_phase_terms_and_late_source_rejected(changes):
    with pytest.raises(ValueError):
        close_engine([close_event(**changes)])


@pytest.mark.parametrize('changes',[
    {'rebalance_mask':None}, {'rebalance_mask':[]}, {'rebalance_mask':['2025-08-28']},
    {'position_adjustment':'hold'}, {'us_cash_day_orders':True},
    {'equity_profit_guard':True}, {'cash_rebalance_retry_sessions':1},
])
def test_rejects_possible_event_day_orders(changes):
    with pytest.raises(ValueError):
        close_engine(**changes)


@pytest.mark.parametrize('problem',['missing_child','invalid_child','fractional_parent'])
def test_close_failure_preserves_parent_and_cash(problem):
    e = close_engine(); e.capital = 10.
    e.positions = {'A.US':holding('A.US',13.5 if problem=='fractional_parent' else 13)}
    data = {} if problem=='missing_child' else quotes()
    if problem=='invalid_child': data['B.US'].loc[DAY,'high'] = 39.
    e.before_rebalance_bar(DAY, data, [])
    with pytest.raises(ValueError): e.after_rebalance_bar(DAY, data, [])
    assert set(e.positions) == {'A.US'} and e.capital == 10.
    assert not e._stock_successor_entitlements and not e._cash_receivables and not e.fill_records


def test_two_classes_preserve_existing_child_and_accumulate_only_received_sleeve():
    other = close_event(symbol='D.US',stock_entitlement_id='fixture-D-to-B',old_issuer_cik='0000000003')
    e = close_engine([close_event(), other]); e.capital = 10.
    e.positions = {s:holding(s,n) for s,n in [('A.US',13),('D.US',5),('B.US',7)]}
    e.before_rebalance_bar(DAY, quotes(), []); e.after_rebalance_bar(DAY, quotes(), [])
    assert e.positions['B.US'].size == 25 and e._pending_child_sales['B.US']['size'] == 18
    e.before_rebalance_bar(pd.Timestamp('2025-08-29'), quotes(), [])
    assert e.positions['B.US'].size == 7 and e.fill_records[0].signed_quantity == -18


@pytest.mark.parametrize('available,allowed', [('2025-11-28T18:00:00Z',True),('2025-11-28T18:00:01Z',False)])
def test_actual_half_day_close_is_1300_standard_time(available, allowed):
    stamp = pd.Timestamp(available)
    action = close_event(date='2025-11-28',legal_date='2025-11-28',last_trade_date='2025-11-26',
        completion_published_at=(stamp-pd.Timedelta(hours=1)).isoformat(),completion_available_at=available)
    if allowed: validate_stock_successor(action,us_cash_account=True,whole_shares=True)
    else:
        with pytest.raises(ValueError,match='processing close'):
            validate_stock_successor(action,us_cash_account=True,whole_shares=True)


def test_missing_exact_processing_session_cannot_apply_late():
    e = close_engine(); e.positions = {'A.US':holding('A.US',13)}
    with pytest.raises(ValueError,match='exact processing'):
        e.before_rebalance_bar(pd.Timestamp('2025-08-29'), quotes(), [])
    assert set(e.positions) == {'A.US'} and not e._stock_successor_entitlements
