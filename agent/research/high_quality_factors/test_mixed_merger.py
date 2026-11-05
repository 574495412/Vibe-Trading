"""Hand-calculated mixed-merger tests on artificial sessions only."""

import numpy as np
import pandas as pd
import pytest
from dataclasses import asdict

from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


def data():
    days = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-27",
                             "2023-02-28", "2023-03-01", "2023-03-02"], tz="America/New_York")
    prices = pd.DataFrame(100., index=days, columns=["OLD", "NEW", "OTHER"])
    scores = pd.DataFrame({"OLD": [3.] * 7, "NEW": [2.] * 7, "OTHER": [1.] * 7}, index=days)
    eligible = pd.DataFrame(True, index=days, columns=prices.columns)
    return days, prices, scores, eligible


def run(days, prices, scores, eligible, actions, signals=None, open_prices=None):
    return replay_cash_account(
        prices if open_prices is None else open_prices, prices, scores, eligible,
        [days[1], days[4]] if signals is None else signals,
        corporate_actions=actions, confirmed_complete_corporate_actions=True,
        session_open_at=pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days),
        session_close_at=pd.Series(days + pd.Timedelta(hours=16), index=days),
    )


def test_mixed_merger_cash_and_stock_are_unavailable_until_distinct_times():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=9, minutes=30),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    result = run(days, prices, scores, eligible, [action])
    shares = 1_000_000 / (100 * 1.001)
    assert result.positions.at[days[3], "OLD"] == 0
    assert result.positions.at[days[5], "NEW"] == 0  # claim is not sellable
    assert result.stock_receivables.at[days[5], "NEW"] == pytest.approx(shares * .5)
    assert result.daily.at[days[5], "receivables"] == pytest.approx(shares * 40)
    assert result.daily.at[days[5], "stock_receivable_value"] == pytest.approx(shares * .5 * 100)
    assert result.daily.at[days[5], "nav"] == pytest.approx(shares * 90)
    buy = result.orders[(result.orders.date == days[5]) & (result.orders.id == "NEW")].iloc[0]
    assert buy.status == "unfilled" and buy.filled_shares == 0 and buy.fee == 0
    assert result.stock_receivables.at[days[6], "NEW"] == 0
    assert result.positions.at[days[6], "NEW"] == pytest.approx(shares * .5)
    assert result.daily.at[days[6], "cash"] == pytest.approx(shares * 40)
    assert result.events.loc[result.events.kind == "stock_delivery", "payment_phase"].iloc[0] == "pre_close"
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        prices, prices, opening, closing, result.stock_receivables)["arithmetic"] == "pass"
    corrupted = result.events.copy()
    corrupted.loc[corrupted.kind == "mixed_merger", "stock_receivable_delta"] *= 1.01
    with pytest.raises(ValueError, match="stock claim"):
        audit_ledger(result.daily, result.positions, result.orders, corrupted,
                     prices, prices, opening, closing, result.stock_receivables)


def test_unsettled_stock_requires_a_mark_and_actual_delivery_time():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    prices.loc[days[3], "NEW"] = np.nan
    action = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=10),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    with pytest.raises(ValueError, match="undelivered stock claim"):
        run(days, prices, scores, eligible, [action], signals=[days[1]])
    missing = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                              pay_available_at=days[6] + pd.Timedelta(hours=10),
                              successor_id="NEW", stock_ratio=.5)
    with pytest.raises(ValueError, match="stock availability"):
        run(days, prices, scores, eligible, [missing], signals=[days[1]])


def test_preopen_stock_delivery_cancels_previously_submitted_successor_order():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=10),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[5] + pd.Timedelta(hours=8))
    opens = prices.copy()
    opens.at[days[5], "NEW"] = np.nan  # halted successor at delivery open
    result = run(days, prices, scores, eligible, [action], open_prices=opens)
    order = result.orders[(result.orders.date == days[5]) & (result.orders.id == "NEW")].iloc[0]
    assert order.status == "cancelled_event" and order.filled_shares == 0 and order.fee == 0
    assert result.events.loc[result.events.kind == "stock_delivery", "payment_phase"].iloc[0] == "pre_open"


def test_changing_future_delivery_does_not_change_prior_positions_orders_or_nav():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    def result(hour):
        action = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                                 pay_available_at=days[6] + pd.Timedelta(hours=10),
                                 successor_id="NEW", stock_ratio=.5,
                                 stock_available_at=days[6] + pd.Timedelta(hours=hour))
        return run(days, prices, scores, eligible, [action])
    early, late = result(10), result(15)
    pd.testing.assert_frame_equal(early.daily.loc[:days[5]], late.daily.loc[:days[5]])
    pd.testing.assert_frame_equal(early.positions.loc[:days[5]], late.positions.loc[:days[5]])
    pd.testing.assert_frame_equal(early.stock_receivables.loc[:days[5]], late.stock_receivables.loc[:days[5]])
    pd.testing.assert_frame_equal(early.orders[early.orders.date <= days[5]],
                                  late.orders[late.orders.date <= days[5]])


@pytest.mark.parametrize("conflict_day", [3, 4, 5, 6])
def test_auditor_rejects_forged_successor_split_through_delivery_day(conflict_day):
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    merger = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=10),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    result = run(days, prices, scores, eligible, [merger])
    split = CorporateAction("NEW", "split", days[conflict_day], days[2], 2.)
    with pytest.raises(ValueError, match="successor action before stock delivery"):
        run(days, prices, scores, eligible, [merger, split])
    # Forge an arithmetically neutral split on zero directly held NEW shares.
    # Without rights-adjustment checks, the unchanged stock claim reconciles.
    fake = pd.DataFrame([{"date": days[conflict_day], "id": "NEW", "kind": "split",
                          "shares_before": 0., "shares_after": 0., "cash_delta": 0.,
                          "receivable_delta": 0., "known_at": days[2], "value": 2.}])
    events = pd.concat([result.events, fake], ignore_index=True).sort_values("date", kind="stable")
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    with pytest.raises(ValueError, match="successor action before stock delivery"):
        audit_ledger(result.daily, result.positions, result.orders, events, prices, prices,
                     opening, closing, result.stock_receivables)


def test_successor_action_after_delivery_session_is_reconstructed():
    days, prices, scores, eligible = data()
    days = days.append(pd.DatetimeIndex([days[-1] + pd.Timedelta(days=1)]))
    prices, scores = (frame.reindex(days).ffill() for frame in (prices, scores))
    eligible = eligible.astype("boolean").reindex(days).ffill()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    prices.at[days[7], "NEW"] = 50.
    merger = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=10),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    split = CorporateAction("NEW", "split", days[7], days[6], 2.)
    result = run(days, prices, scores, eligible, [merger, split])
    assert result.positions.at[days[7], "NEW"] == pytest.approx(result.positions.at[days[6], "NEW"] * 2)
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


def test_independent_strategy_audit_accounts_for_undelivered_stock_at_signal():
    idx = pd.date_range("2004-01-01 16:00", "2005-03-10 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"OLD": 100 * np.exp(t * .0003), "NEW": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    prices = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    event_day = pd.Timestamp("2005-02-15 16:00", tz=idx.tz)
    member.loc[event_day:, "OLD"] = False
    prices.loc[event_day:, "OLD"] = np.nan
    adjusted.loc[event_day:, "OLD"] = np.nan
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    action = CorporateAction("OLD", "mixed_merger", event_day, event_day - pd.Timedelta(days=1), 40.,
                             pd.Timestamp("2005-03-04", tz=idx.tz),
                             pay_available_at=pd.Timestamp("2005-03-04 10:00", tz=idx.tz),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=pd.Timestamp("2005-03-03 10:00", tz=idx.tz))
    result = replay_cash_account(prices, prices, scores, member, signals, corporate_actions=[action],
                                 confirmed_complete_corporate_actions=True, session_open_at=opening,
                                 session_close_at=closing)
    feb_end = pd.Timestamp("2005-02-28 16:00", tz=idx.tz)
    assert result.selections[feb_end] == ("NEW",)
    assert result.stock_receivables.at[feb_end, "NEW"] > 0
    assert (result.daily.cash >= 0).all()
    audit = audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                           result.positions, result.orders, result.selections, result.events,
                           pd.DataFrame([asdict(action)]), stock_receivables=result.stock_receivables)
    assert audit["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"
    wrong_source = asdict(action)
    wrong_source["value"] = action.value * (1 + 5e-11)
    with pytest.raises(ValueError, match="action value"):
        audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, result.events,
                       pd.DataFrame([wrong_source]), stock_receivables=result.stock_receivables)
    # Forging both the source and event cannot make conditional rights
    # compatible with the fixed-ratio contract understood by the replay.
    forged_events = result.events.copy()
    forged_events["entitlement_policy"] = forged_events["entitlement_policy"].astype(object)
    forged_events.loc[forged_events.kind == "mixed_merger", "entitlement_policy"] = "unsupported_conditional_rights"
    forged_action = asdict(action)
    forged_action["entitlement_policy"] = "unsupported_conditional_rights"
    with pytest.raises(ValueError, match="entitlement policy"):
        audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, forged_events,
                       pd.DataFrame([forged_action]), stock_receivables=result.stock_receivables)
    with pytest.raises(ValueError, match="entitlement policy"):
        audit_ledger(result.daily, result.positions, result.orders, forged_events, prices, prices,
                     opening, closing, result.stock_receivables)
