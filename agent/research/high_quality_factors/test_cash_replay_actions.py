"""Independent arithmetic checks for the limited corporate-action model."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import (
    CorporateAction, FEE_RATE, INITIAL_CASH, replay_cash_account,
)


def inputs():
    dates = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01",
                              "2023-02-27", "2023-02-28", "2023-03-01",
                              "2023-03-02"], tz="America/New_York")
    ids = list("ABCDEFGHIJ")
    opens = pd.DataFrame(100.0, index=dates, columns=ids)
    closes = opens.copy()
    scores = pd.DataFrame(np.tile(np.arange(10, 0, -1), (len(dates), 1)),
                          index=dates, columns=ids)
    eligible = pd.DataFrame(True, index=dates, columns=ids)
    return dates, opens, closes, scores, eligible


def replay(fixture, events, signals=None, **kwargs):
    dates, opens, closes, scores, eligible = fixture
    return replay_cash_account(
        opens, closes, scores, eligible,
        [dates[1], dates[4]] if signals is None else signals,
        corporate_actions=events, confirmed_complete_corporate_actions=True,
        session_open_at=pd.Series(dates + pd.Timedelta(hours=9, minutes=30), index=dates),
        session_close_at=pd.Series(dates + pd.Timedelta(hours=16), index=dates),
        **kwargs,
    )


def test_dividend_is_earned_before_open_and_paid_after_sale():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    # Price falls by the dividend at ex-date; sell the position next month.
    closes.loc[dates[3]:, "A"] = 98.0
    opens.loc[dates[3]:, "A"] = 98.0
    scores.at[dates[4], "B"] = 20
    action = CorporateAction("A", "cash_dividend", dates[3], dates[2], 2.0, dates[6],
                             pay_available_at=dates[6] + pd.Timedelta(hours=9, minutes=30))
    result = replay(data, [action])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert result.daily.at[dates[3], "receivables"] == pytest.approx(shares * 2)
    assert result.daily.at[dates[3], "cash"] == pytest.approx(0)
    assert result.daily.at[dates[3], "nav"] == pytest.approx(shares * 100)
    assert result.positions.at[dates[5], "A"] == pytest.approx(0)
    assert result.daily.at[dates[5], "receivables"] == pytest.approx(shares * 2)
    assert result.daily.at[dates[6], "receivables"] == 0
    assert result.daily.at[dates[6], "cash"] == pytest.approx(shares * 2, abs=1e-7)
    accrual, payment = result.events.to_dict("records")
    assert accrual["receivable_delta"] == pytest.approx(shares * 2)
    assert payment["claim_kind"] == "cash_dividend"
    assert payment["cash_delta"] == pytest.approx(shares * 2)
    assert payment["receivable_delta"] == pytest.approx(-shares * 2)


def test_purchase_on_ex_date_has_no_dividend_entitlement():
    data = inputs()
    dates = data[0]
    action = CorporateAction("A", "cash_dividend", dates[2], dates[1], 2, dates[3],
                             pay_available_at=dates[3] + pd.Timedelta(hours=9, minutes=30))
    result = replay(data, [action])
    assert result.events.iloc[0]["shares_before"] == 0
    assert result.events.iloc[0]["receivable_delta"] == 0
    assert result.daily["receivables"].eq(0).all()
    assert result.positions.at[dates[2], "A"] > 0


def test_split_after_signal_cancels_only_affected_pending_order():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    scores.at[dates[4], "B"] = 20
    opens.loc[dates[5]:, "A"] = 50
    closes.loc[dates[5]:, "A"] = 50
    action = CorporateAction("A", "split", dates[5], dates[4], 2)
    result = replay(data, [action])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert result.positions.at[dates[5], "A"] == pytest.approx(2 * shares)
    assert result.daily.at[dates[5], "nav"] == pytest.approx(shares * 100)
    sale = result.orders[(result.orders.date == dates[5]) & (result.orders.id == "A")].iloc[0]
    assert sale.status == "cancelled_event"
    assert sale.requested_shares == pytest.approx(-shares)
    assert sale.filled_shares == 0
    assert result.events.iloc[0].shares_after == pytest.approx(2 * shares)


def test_cash_delisting_creates_claim_and_requires_no_price():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    opens.loc[dates[3]:, "A"] = np.nan
    closes.loc[dates[3]:, "A"] = np.nan
    eligible.loc[dates[3]:, "A"] = False
    action = CorporateAction("A", "cash_delisting", dates[3], dates[2], 30, dates[5],
                             pay_available_at=dates[5] + pd.Timedelta(hours=9, minutes=30))
    result = replay(data, [action], signals=[dates[1]])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert result.positions.at[dates[3], "A"] == 0
    assert result.daily.at[dates[3], "cash"] == pytest.approx(0, abs=1e-7)
    assert result.daily.at[dates[3], "receivables"] == pytest.approx(shares * 30)
    assert result.daily.at[dates[3], "nav"] == pytest.approx(shares * 30)
    assert result.daily.at[dates[5], "cash"] == pytest.approx(shares * 30)
    assert result.daily.at[dates[5], "receivables"] == 0
    assert result.events.iloc[1].claim_kind == "cash_delisting"


def test_cash_delisting_cancels_pending_buy_and_may_be_worthless():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    eligible.loc[dates[2]:, "A"] = False
    action = CorporateAction("A", "cash_delisting", dates[2], dates[1], 0, dates[2],
                             pay_available_at=dates[2] + pd.Timedelta(hours=9, minutes=30))
    result = replay(data, [action], signals=[dates[1]])
    order = result.orders.iloc[0]
    assert order.id == "A" and order.status == "cancelled_event"
    assert result.daily.at[dates[2], "cash"] == INITIAL_CASH
    assert result.positions.at[dates[2], "A"] == 0


def test_delisting_cancels_pending_sale_and_settlement_is_not_spendable_early():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    scores.at[dates[4], "B"] = 20
    eligible.loc[dates[5]:, "A"] = False
    opens.loc[dates[5]:, "A"] = np.nan
    closes.loc[dates[5]:, "A"] = np.nan
    action = CorporateAction("A", "cash_delisting", dates[5], dates[4], 40, dates[6],
                             pay_available_at=dates[6] + pd.Timedelta(hours=9, minutes=30))
    result = replay(data, [action])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    sale = result.orders[(result.orders.date == dates[5]) & (result.orders.id == "A")].iloc[0]
    buy = result.orders[(result.orders.date == dates[5]) & (result.orders.id == "B")].iloc[0]
    assert sale.status == "cancelled_event" and sale.requested_shares == pytest.approx(-shares)
    assert buy.filled_shares == 0 and buy.status == "unfilled"
    assert result.daily.at[dates[5], "receivables"] == pytest.approx(shares * 40)
    assert result.daily.at[dates[6], "cash"] == pytest.approx(shares * 40)


def test_non_session_payment_credits_next_session_and_unpaid_claim_marks_nav():
    data = inputs()
    dates = data[0]
    # Saturday is after the ex-date; the next observed session is Monday.
    weekend = pd.Timestamp("2023-03-04", tz="America/New_York")
    action = CorporateAction("A", "cash_dividend", dates[3], dates[2], 1, weekend,
                             pay_available_at=weekend + pd.Timedelta(hours=12))
    short = replay(data, [action], signals=[dates[1]])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert short.daily.iloc[-1].receivables == pytest.approx(shares)
    assert not short.events.kind.eq("cash_payment").any()
    monday = pd.Timestamp("2023-03-06", tz="America/New_York")
    expanded = tuple(pd.concat([frame, frame.iloc[[-1]].set_axis([monday])])
                     for frame in data[1:])
    long_data = (dates.append(pd.DatetimeIndex([monday])), *expanded)
    paid = replay(long_data, [action], signals=[dates[1]])
    assert paid.events.iloc[-1].date == monday
    assert paid.daily.iloc[-1].receivables == 0
    assert paid.daily.iloc[-1].cash == pytest.approx(shares)


@pytest.mark.parametrize("change", ["currency", "unknown", "missing_pay", "duplicate", "late", "membership"])
def test_unsupported_or_ambiguous_events_fail_closed(change):
    data = inputs()
    dates, _, _, _, eligible = data
    event = CorporateAction("A", "cash_dividend", dates[3], dates[2], 2, dates[5],
                            pay_available_at=dates[5] + pd.Timedelta(hours=9, minutes=30))
    events = [event]
    if change == "currency":
        events = [CorporateAction("A", "cash_dividend", dates[3], dates[2], 2, dates[5], "EUR")]
    elif change == "unknown":
        events = [CorporateAction("A", "stock_merger", dates[3], dates[2], 2, dates[5])]
    elif change == "missing_pay":
        events = [CorporateAction("A", "cash_dividend", dates[3], dates[2], 2)]
    elif change == "duplicate":
        events = [event, event]
    elif change == "late":
        events = [CorporateAction("A", "cash_dividend", dates[3], dates[4], 2, dates[5])]
    elif change == "membership":
        events = [CorporateAction("A", "cash_delisting", dates[3], dates[2], 30, dates[5],
                                  pay_available_at=dates[5] + pd.Timedelta(hours=9, minutes=30))]
    with pytest.raises(ValueError):
        replay(data, events)


def test_action_coverage_must_be_declared():
    dates, opens, closes, scores, eligible = inputs()
    with pytest.raises(ValueError, match="coverage"):
        replay_cash_account(opens, closes, scores, eligible, [dates[1]], corporate_actions=[])


def test_same_day_after_open_event_cannot_cancel_opening_order():
    data = inputs()
    dates = data[0]
    # A same-date timestamp later than 09:30 must not affect that open.
    event = CorporateAction("A", "split", dates[2], dates[2] + pd.Timedelta(hours=10), 2)
    with pytest.raises(ValueError, match="availability"):
        replay(data, [event])


def test_cash_available_after_open_cannot_fund_that_open():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    scores.at[dates[4], "B"] = 20
    event = CorporateAction("A", "cash_dividend", dates[3], dates[2], 2, dates[5],
                            pay_available_at=dates[5] + pd.Timedelta(hours=10))
    result = replay(data, [event])
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    # The ex-dividend shares are sold at open. Only sale proceeds, not the
    # 10:00 dividend, can fund B's same-open purchase.
    assert result.positions.at[dates[5], "B"] == pytest.approx(shares * (1 - FEE_RATE) / (1 + FEE_RATE))
    assert result.daily.at[dates[5], "receivables"] == 0
    assert result.daily.at[dates[5], "cash"] == pytest.approx(shares * 2)
    assert result.daily.at[dates[6], "receivables"] == 0
    assert result.daily.at[dates[6], "cash"] == pytest.approx(shares * 2)
    assert result.events.iloc[-1].date == dates[5]
    assert result.events.iloc[-1].payment_phase == "pre_close"
    assert result.events.iloc[-1].pay_available_at == dates[5] + pd.Timedelta(hours=10)


def test_cash_event_requires_actual_availability_timestamp():
    data = inputs()
    dates = data[0]
    event = CorporateAction("A", "cash_dividend", dates[3], dates[2], 2, dates[5])
    with pytest.raises(ValueError, match="actual availability"):
        replay(data, [event])


def test_actions_reject_naive_sessions_and_ambiguous_open_times():
    data = inputs()
    dates, opens, closes, scores, eligible = data
    event = CorporateAction("A", "split", dates[2], dates[1], 2)
    for frame in (opens, closes, scores, eligible):
        frame.index = frame.index.tz_localize(None)
    dates = dates.tz_localize(None)
    with pytest.raises(ValueError, match="timezone-aware"):
        replay((dates, opens, closes, scores, eligible), [event])
    data = inputs()
    dates, opens, closes, scores, eligible = data
    event = CorporateAction("A", "split", dates[2], dates[1], 2)
    with pytest.raises(ValueError, match="09:30"):
        replay_cash_account(opens, closes, scores, eligible, [dates[1]],
                            corporate_actions=[event], confirmed_complete_corporate_actions=True,
                            session_open_at=pd.Series(dates + pd.Timedelta(hours=16), index=dates),
                            session_close_at=pd.Series(dates + pd.Timedelta(hours=16), index=dates))


def test_close_time_index_allows_same_day_cash_payment_before_open():
    dates, opens, closes, scores, eligible = inputs()
    close_index = dates + pd.Timedelta(hours=16)
    for frame in (opens, closes, scores, eligible):
        frame.index = close_index
    session_opens = pd.Series(dates + pd.Timedelta(hours=9, minutes=30), index=close_index)
    action = CorporateAction("A", "cash_dividend", close_index[3],
                             dates[3] + pd.Timedelta(hours=8), 2, dates[3],
                             pay_available_at=dates[3] + pd.Timedelta(hours=9))
    result = replay_cash_account(opens, closes, scores, eligible, [close_index[1]],
                                 corporate_actions=[action], confirmed_complete_corporate_actions=True,
                                 session_open_at=session_opens,
                                 session_close_at=pd.Series(close_index, index=close_index))
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert result.daily.at[close_index[3], "cash"] == pytest.approx(shares * 2, abs=1e-7)
    assert result.daily.at[close_index[3], "receivables"] == 0


@pytest.mark.parametrize("available_hour,expected_phase,expected_session", [(12, "pre_close", 5), (14, "pre_open", 6)])
def test_early_close_uses_actual_close_for_payment_timing(available_hour, expected_phase, expected_session):
    dates, opens, closes, scores, eligible = inputs()
    event = CorporateAction("A", "cash_dividend", dates[3], dates[2], 2, dates[5],
                            pay_available_at=dates[5] + pd.Timedelta(hours=available_hour))
    session_opens = pd.Series(dates + pd.Timedelta(hours=9, minutes=30), index=dates)
    session_closes = pd.Series(dates + pd.Timedelta(hours=16), index=dates)
    session_closes.loc[dates[5]] = dates[5] + pd.Timedelta(hours=13)
    result = replay_cash_account(opens, closes, scores, eligible, [dates[1]],
                                 corporate_actions=[event], confirmed_complete_corporate_actions=True,
                                 session_open_at=session_opens, session_close_at=session_closes)
    paid = result.events[result.events.kind == "cash_payment"].iloc[0]
    assert paid.payment_phase == expected_phase
    assert paid.date == dates[expected_session]
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    if available_hour == 14:
        assert result.daily.at[dates[5], "receivables"] == pytest.approx(shares * 2)
        assert result.daily.at[dates[5], "cash"] == pytest.approx(0, abs=1e-7)
