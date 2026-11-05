"""Restricted ex-entitlement stock distributions, on artificial data only."""

from dataclasses import asdict

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


def fixture():
    days = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-27",
                             "2023-02-28", "2023-03-01", "2023-03-02", "2023-03-03"],
                            tz="America/New_York")
    prices = pd.DataFrame({"PARENT": 100., "CHILD": 20., "OTHER": 100.}, index=days)
    prices.loc[days[5]:, "PARENT"] = 80.
    scores = pd.DataFrame({"PARENT": 3., "CHILD": 1., "OTHER": 2.}, index=days)
    member = pd.DataFrame(True, index=days, columns=prices.columns)
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    return days, prices, scores, member, opening, closing


def action(days, *, available=None, policy="previous_close_no_due_bill", ratio=1.0, **kw):
    return CorporateAction("PARENT", "stock_spinoff", days[5], days[4], 0.,
                           successor_id="CHILD", stock_ratio=ratio,
                           stock_available_at=available if available is not None else days[6] + pd.Timedelta(hours=10),
                           entitlement_policy=policy, **kw)


def replay(days, prices, scores, member, opening, closing, actions):
    return replay_cash_account(prices, prices, scores, member, [days[1], days[4]],
                               corporate_actions=actions, confirmed_complete_corporate_actions=True,
                               session_open_at=opening, session_close_at=closing)


def test_previous_close_entitlement_survives_parent_sale_on_ex_date():
    days, prices, scores, member, opening, closing = fixture()
    scores.loc[days[4], ["PARENT", "OTHER"]] = [1., 3.]
    result = replay(days, prices, scores, member, opening, closing, [action(days)])
    before = 1_000_000 / (100 * 1.001)
    event = result.events[result.events.kind == "stock_spinoff"].iloc[0]
    assert event.shares_before == pytest.approx(before)
    assert event.shares_after == pytest.approx(before)
    assert event.stock_receivable_delta == pytest.approx(before)
    assert result.positions.at[days[5], "PARENT"] == pytest.approx(0.)
    assert result.stock_receivables.at[days[5], "CHILD"] == pytest.approx(before)
    assert result.positions.at[days[5], "CHILD"] == 0
    parent_order = result.orders[(result.orders.date == days[5]) & (result.orders.id == "PARENT")].iloc[0]
    assert parent_order.status == "filled" and parent_order.filled_shares == pytest.approx(-before)
    assert result.positions.at[days[6], "CHILD"] == pytest.approx(before)
    assert result.events.loc[result.events.kind == "stock_delivery", "payment_phase"].iloc[0] == "pre_close"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


def test_parent_bought_at_ex_open_does_not_receive_child():
    days, prices, scores, member, opening, closing = fixture()
    scores.loc[days[1], ["PARENT", "OTHER"]] = [1., 3.]
    result = replay(days, prices, scores, member, opening, closing, [action(days)])
    event = result.events[result.events.kind == "stock_spinoff"].iloc[0]
    assert event.shares_before == event.stock_receivable_delta == 0
    assert result.positions.at[days[5], "PARENT"] > 0
    assert result.stock_receivables.at[days[5], "CHILD"] == 0
    assert result.positions.at[days[6], "CHILD"] == 0


def test_no_parent_shares_leaves_child_order_unchanged():
    days, prices, scores, member, opening, closing = fixture()
    scores.loc[days[1], ["PARENT", "OTHER"]] = [1., 3.]
    scores.loc[days[4], ["PARENT", "CHILD", "OTHER"]] = [1., 3., 2.]
    result = replay(days, prices, scores, member, opening, closing, [action(days)])
    event = result.events[result.events.kind == "stock_spinoff"].iloc[0]
    assert event.shares_before == event.stock_receivable_delta == 0
    order = result.orders[(result.orders.date == days[5]) & (result.orders.id == "CHILD")].iloc[0]
    assert order.status in {"filled", "partial"} and order.filled_shares > 0
    assert result.positions.at[days[5], "CHILD"] > 0
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


@pytest.mark.parametrize("delivery_hour,phase", [(9.5, "pre_open"), (10., "pre_close")])
def test_child_order_cancelled_and_delivery_is_not_backdated(delivery_hour, phase):
    days, prices, scores, member, opening, closing = fixture()
    scores.loc[days[4], ["PARENT", "CHILD"]] = [1., 3.]
    a = action(days, available=days[5] + pd.Timedelta(hours=delivery_hour))
    result = replay(days, prices, scores, member, opening, closing, [a])
    order = result.orders[(result.orders.date == days[5]) & (result.orders.id == "CHILD")].iloc[0]
    assert order.status == "cancelled_event" and order.filled_shares == 0
    delivery = result.events[result.events.kind == "stock_delivery"].iloc[0]
    assert delivery.payment_phase == phase
    assert result.positions.at[days[5], "CHILD"] == pytest.approx(1_000_000 / (100 * 1.001))
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


def test_missing_child_mark_or_unsupported_entitlement_fails_closed():
    days, prices, scores, member, opening, closing = fixture()
    no_mark = prices.copy()
    no_mark.at[days[5], "CHILD"] = np.nan
    with pytest.raises(ValueError, match="undelivered stock claim"):
        replay(days, no_mark, scores, member, opening, closing, [action(days)])
    for policy in (None, "due_bill", "record_date", "unknown"):
        with pytest.raises(ValueError, match="entitlement"):
            replay(days, prices, scores, member, opening, closing, [action(days, policy=policy)])
    with pytest.raises(ValueError, match="cash payment"):
        replay(days, prices, scores, member, opening, closing,
               [action(days, pay_date=days[6], pay_available_at=days[6] + pd.Timedelta(hours=10))])


@pytest.mark.parametrize("day_index", [5, 6])
def test_child_action_through_delivery_session_fails_in_replay_and_auditor(day_index):
    days, prices, scores, member, opening, closing = fixture()
    spin = action(days)
    result = replay(days, prices, scores, member, opening, closing, [spin])
    split = CorporateAction("CHILD", "split", days[day_index], days[4], 2.)
    with pytest.raises(ValueError, match="successor action before stock delivery"):
        replay(days, prices, scores, member, opening, closing, [spin, split])
    fake = pd.DataFrame([{"date": days[day_index], "id": "CHILD", "kind": "split",
                          "shares_before": 0., "shares_after": 0., "cash_delta": 0.,
                          "receivable_delta": 0., "known_at": days[4], "value": 2.}])
    forged = pd.concat([result.events, fake], ignore_index=True).sort_values("date", kind="stable")
    with pytest.raises(ValueError, match="successor action before stock delivery"):
        audit_ledger(result.daily, result.positions, result.orders, forged, prices, prices,
                     opening, closing, result.stock_receivables)


def test_later_delivery_does_not_change_prior_positions_and_orders():
    days, prices, scores, member, opening, closing = fixture()
    a = replay(days, prices, scores, member, opening, closing,
               [action(days, available=days[6] + pd.Timedelta(hours=10))])
    b = replay(days, prices, scores, member, opening, closing,
               [action(days, available=days[6] + pd.Timedelta(hours=15))])
    pd.testing.assert_frame_equal(a.daily.loc[:days[5]], b.daily.loc[:days[5]])
    pd.testing.assert_frame_equal(a.positions.loc[:days[5]], b.positions.loc[:days[5]])
    pd.testing.assert_frame_equal(a.orders[a.orders.date <= days[5]], b.orders[b.orders.date <= days[5]])


def test_strategy_and_ledger_reconstruct_stock_spinoff_independently():
    idx = pd.date_range("2004-01-01 16:00", "2005-04-10 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"PARENT": 100 * np.exp(t * .0003), "CHILD": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    raw = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    event_day = pd.Timestamp("2005-02-15 16:00", tz=idx.tz)
    action_record = CorporateAction("PARENT", "stock_spinoff", event_day, event_day - pd.Timedelta(days=1), 0.,
                                     successor_id="CHILD", stock_ratio=.2,
                                     stock_available_at=pd.Timestamp("2005-03-03 10:00", tz=idx.tz),
                                     entitlement_policy="previous_close_no_due_bill")
    result = replay_cash_account(raw, raw, scores, member, signals, corporate_actions=[action_record],
                                 confirmed_complete_corporate_actions=True, session_open_at=opening,
                                 session_close_at=closing)
    assert result.stock_receivables.at[pd.Timestamp("2005-02-28 16:00", tz=idx.tz), "CHILD"] > 0
    audit = audit_strategy(adjusted, raw, raw, member, known, scores, result.daily, result.positions,
                           result.orders, result.selections, result.events, pd.DataFrame([asdict(action_record)]),
                           stock_receivables=result.stock_receivables)
    assert audit["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, raw, raw,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


@pytest.mark.parametrize("had_parent", [False, True])
def test_strategy_audit_handles_ex_date_orders_with_and_without_entitlement(had_parent):
    idx = pd.date_range("2004-01-01 16:00", "2005-03-04 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"PARENT": 100 * np.exp(t * .0003), "CHILD": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    # February's signal sees this child move; January's 21-day skip does not.
    adjusted.loc["2005-01-15":, "CHILD"] *= 4
    if not had_parent:
        adjusted.loc["2004-12-01":, "OTHER"] *= 2
    raw = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    event_day = pd.Timestamp("2005-03-01 16:00", tz=idx.tz)
    action_record = CorporateAction("PARENT", "stock_spinoff", event_day, event_day - pd.Timedelta(days=1), 0.,
                                     successor_id="CHILD", stock_ratio=.2,
                                     stock_available_at=pd.Timestamp("2005-03-02 10:00", tz=idx.tz),
                                     entitlement_policy="previous_close_no_due_bill")
    result = replay_cash_account(raw, raw, scores, member, signals, corporate_actions=[action_record],
                                 confirmed_complete_corporate_actions=True, session_open_at=opening,
                                 session_close_at=closing)
    jan = pd.Timestamp("2005-01-31 16:00", tz=idx.tz)
    feb = pd.Timestamp("2005-02-28 16:00", tz=idx.tz)
    assert result.selections[jan] == (("PARENT",) if had_parent else ("OTHER",))
    assert result.selections[feb] == ("CHILD",)
    child = result.orders[(result.orders.date == event_day) & (result.orders.id == "CHILD")].iloc[0]
    if had_parent:
        assert child.status == "cancelled_event" and child.filled_shares == 0
        assert result.stock_receivables.at[event_day, "CHILD"] > 0
    else:
        assert child.status in {"filled", "partial"} and child.filled_shares > 0
        assert result.stock_receivables.at[event_day, "CHILD"] == 0
    assert audit_strategy(adjusted, raw, raw, member, known, scores, result.daily, result.positions,
                          result.orders, result.selections, result.events, pd.DataFrame([asdict(action_record)]),
                          stock_receivables=result.stock_receivables)["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, raw, raw,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"
