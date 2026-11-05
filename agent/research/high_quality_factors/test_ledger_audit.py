"""Manual ledger oracle and corruption tests for independent reconstruction."""

import pandas as pd
import pytest

from research.high_quality_factors.ledger_audit import audit_ledger


def _ledger():
    days = pd.date_range("2024-01-02", periods=4, freq="B", tz="America/New_York")
    open_times = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    close_times = pd.Series(days + pd.Timedelta(hours=16), index=days)
    opens = pd.DataFrame({"A": [10., 5., 5., 5.]}, index=days)
    closes = opens.copy()
    positions = pd.DataFrame({"A": [100., 200., 200., 200.]}, index=days)
    daily = pd.DataFrame({
        "cash": [998999., 998999., 998999., 999099.],
        "receivables": [0., 0., 100., 0.],
        "nav": [999999., 999999., 1000099., 1000099.],
        "fees": [1., 0., 0., 0.],
        "traded_notional": [1000., 0., 0., 0.],
    }, index=days)
    orders = pd.DataFrame([{
        "date": days[0], "id": "A", "requested_shares": 100.,
        "filled_shares": 100., "price": 10., "fee": 1., "status": "filled",
    }])
    events = pd.DataFrame([
        {"date": days[1], "id": "A", "kind": "split", "shares_before": 100.,
         "shares_after": 200., "cash_delta": 0., "receivable_delta": 0.,
         "pay_date": pd.NaT, "pay_available_at": pd.NaT, "known_at": days[0], "value": 2., "claim_kind": None, "payment_phase": None},
        {"date": days[2], "id": "A", "kind": "cash_dividend", "shares_before": 200.,
         "shares_after": 200., "cash_delta": 0., "receivable_delta": 100.,
         "pay_date": days[3], "pay_available_at": open_times.iloc[3], "known_at": days[1], "value": .5, "claim_kind": None, "payment_phase": None},
        {"date": days[3], "id": "A", "kind": "cash_payment", "shares_before": 200.,
         "shares_after": 200., "cash_delta": 100., "receivable_delta": -100.,
         "pay_date": days[3], "pay_available_at": open_times.iloc[3], "known_at": days[1], "value": None, "claim_kind": "cash_dividend", "payment_phase": "pre_open"},
    ])
    return daily, positions, orders, events, opens, closes, open_times, close_times


def test_reconstructs_cash_position_claims_and_nav_from_independent_ledger():
    result = audit_ledger(*_ledger())
    assert result == {"arithmetic": "pass", "sessions": 4,
                      "source_completeness": "unknown", "execution_realism": "unknown"}


@pytest.mark.parametrize("field", ["nav", "cash", "receivables", "fees", "traded_notional"])
def test_rejects_daily_tampering(field):
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    daily.iloc[-1, daily.columns.get_loc(field)] += 10
    with pytest.raises(ValueError, match="ledger mismatch"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


@pytest.mark.parametrize("field,value", [("shares_after", 201.), ("receivable_delta", 99.)])
def test_rejects_invalid_event(field, value):
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    events.loc[1, field] = value
    with pytest.raises(ValueError, match="ledger mismatch"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


def test_rejects_omitted_payment_and_wrong_fill_price():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    with pytest.raises(ValueError, match="payment missing"):
        audit_ledger(daily, positions, orders, events.iloc[:-1], opens, closes, open_times, close_times)
    orders.loc[0, "price"] = 11
    with pytest.raises(ValueError, match="fill versus open"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


def test_reconstructs_replay_with_split_dividend_and_cash_delisting():
    from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account

    days = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01",
                             "2023-02-02", "2023-02-03", "2023-02-06", "2023-02-07"], tz="America/New_York")
    open_times = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    close_times = pd.Series(days + pd.Timedelta(hours=16), index=days)
    opens = pd.DataFrame({"A": [100., 100., 100., 50., 49., None, None],
                          "B": [100.] * 7}, index=days)
    closes = opens.copy()
    scores = pd.DataFrame({"A": [2.] * 7, "B": [1.] * 7}, index=days)
    eligible = pd.DataFrame(True, index=days, columns=opens.columns)
    eligible.loc[days[5]:, "A"] = False
    actions = [
        CorporateAction("A", "split", days[3], days[2], 2.),
        CorporateAction("A", "cash_dividend", days[4], days[3], 1., days[6], pay_available_at=open_times.iloc[6]),
        CorporateAction("A", "cash_delisting", days[5], days[4], 40., days[6], pay_available_at=open_times.iloc[6]),
    ]
    result = replay_cash_account(opens, closes, scores, eligible, [days[1]],
                                 corporate_actions=actions, confirmed_complete_corporate_actions=True, session_open_at=open_times, session_close_at=close_times)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        opens, closes, open_times, close_times)["arithmetic"] == "pass"
    bad = result.events.copy()
    bad.loc[bad.kind == "cash_delisting", "receivable_delta"] += 1
    with pytest.raises(ValueError, match="action receivable"):
        audit_ledger(result.daily, result.positions, result.orders, bad, opens, closes, open_times, close_times)


def test_rejects_fill_on_delisting_session():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    bad = pd.DataFrame([{
        "date": daily.index[0], "id": "A", "kind": "cash_delisting",
        "shares_before": 0., "shares_after": 0., "cash_delta": 0.,
        "receivable_delta": 0., "pay_date": daily.index[1], "pay_available_at": open_times.iloc[1], "known_at": daily.index[0], "value": 1.,
        "claim_kind": None, "payment_phase": None,
    }])
    with pytest.raises(ValueError, match="must be cancelled"):
        audit_ledger(daily, positions, orders, pd.concat([bad, events], ignore_index=True), opens, closes, open_times, close_times)


def test_rejects_borrowing_even_if_same_day_sell_repays_cash():
    days = pd.date_range("2024-01-02", periods=2, freq="B")
    prices = pd.DataFrame({"A": [100., 100.], "B": [100., 100.]}, index=days)
    positions = pd.DataFrame({"A": [9000., 0.], "B": [0., 8000.]}, index=days)
    daily = pd.DataFrame({"cash": [99100., 197400.], "receivables": [0., 0.],
                          "nav": [999100., 997400.], "fees": [900., 1700.],
                          "traded_notional": [900000., 1700000.]}, index=days)
    orders = pd.DataFrame([
        {"date": days[0], "id": "A", "requested_shares": 9000., "filled_shares": 9000., "price": 100., "fee": 900., "status": "filled"},
        {"date": days[1], "id": "B", "requested_shares": 8000., "filled_shares": 8000., "price": 100., "fee": 800., "status": "filled"},
        {"date": days[1], "id": "A", "requested_shares": -9000., "filled_shares": -9000., "price": 100., "fee": 900., "status": "filled"},
    ])
    events = pd.DataFrame(columns=["date", "id", "kind", "shares_before", "shares_after",
                                   "cash_delta", "receivable_delta", "pay_date", "pay_available_at", "known_at", "value", "claim_kind", "payment_phase"])
    with pytest.raises(ValueError, match="negative cash"):
        audit_ledger(daily, positions, orders, events, prices, prices)


def test_rejects_falsely_claimed_event_cancellation():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    orders.loc[0, ["filled_shares", "price", "fee", "status"]] = [0., None, 0., "cancelled_event"]
    with pytest.raises(ValueError, match="no corresponding event"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


def test_intraday_payment_is_reconstructed_only_after_open_orders():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    available = open_times.iloc[-1] + pd.Timedelta(minutes=30)
    events.loc[1:, "pay_available_at"] = available
    events.loc[2, "payment_phase"] = "pre_close"
    assert audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)["arithmetic"] == "pass"
    events.loc[2, "payment_phase"] = "pre_open"
    with pytest.raises(ValueError, match="premature payment"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


def test_rejects_action_first_known_after_open():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    events.loc[0, "known_at"] = open_times.iloc[1] + pd.Timedelta(minutes=1)
    with pytest.raises(ValueError, match="not known by session open"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


def test_reconstructs_replay_with_intraday_payment_after_open_trading():
    from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account

    days = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-27",
                             "2023-02-28", "2023-03-01", "2023-03-02"], tz="America/New_York")
    open_times = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    close_times = pd.Series(days + pd.Timedelta(hours=16), index=days)
    opens = pd.DataFrame({"A": [100.] * 7, "B": [100.] * 7}, index=days)
    closes = opens.copy()
    scores = pd.DataFrame({"A": [2.] * 7, "B": [1.] * 7}, index=days)
    scores.loc[days[4], "B"] = 3.
    eligible = pd.DataFrame(True, index=days, columns=opens.columns)
    action = CorporateAction("A", "cash_dividend", days[3], days[2], 2., days[5],
                             pay_available_at=days[5] + pd.Timedelta(hours=10))
    result = replay_cash_account(opens, closes, scores, eligible, [days[1], days[4]],
                                 corporate_actions=[action], confirmed_complete_corporate_actions=True,
                                 session_open_at=open_times, session_close_at=close_times)
    assert result.events.iloc[-1].payment_phase == "pre_close"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        opens, closes, open_times, close_times)["arithmetic"] == "pass"


def test_utc_midnight_session_labels_use_label_dates_for_alignment():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    old_dates = daily.index
    new_dates = old_dates.tz_localize(None).tz_localize("UTC")
    mapping = dict(zip(old_dates, new_dates))
    for frame in (daily, positions, opens, closes, open_times, close_times):
        frame.index = new_dates
    orders["date"] = orders["date"].map(mapping)
    events["date"] = events["date"].map(mapping)
    assert audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)["arithmetic"] == "pass"


def test_rejects_non_midnight_payment_date_label():
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    events.loc[1:, "pay_date"] = daily.index[-1] + pd.Timedelta(hours=12)
    with pytest.raises(ValueError, match="invalid payment date"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


@pytest.mark.parametrize("fee", [-1e-8, 1e-8])
def test_zero_fill_must_have_exactly_zero_fee(fee):
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    orders.loc[0, ["filled_shares", "price", "fee", "status"]] = [0., None, fee, "unfilled"]
    with pytest.raises(ValueError, match="fee"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)
