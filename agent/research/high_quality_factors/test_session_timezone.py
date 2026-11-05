"""Equivalent session instants must use New York exchange calendar dates."""

from dataclasses import asdict
from importlib.metadata import version

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.calendar_check import check_xnys_calendar
from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


def test_duplicate_membership_records_use_new_york_session_date():
    # Both instants are on Jan 31 in New York, but fall on different dates in
    # Shanghai. A non-exchange-local uniqueness check would accept both.
    idx = pd.DatetimeIndex(["2023-01-31 15:00Z", "2023-01-31 21:00Z"]).tz_convert("Asia/Shanghai")
    member = pd.DataFrame({"A": [True, True]}, index=idx, dtype="boolean")
    known = pd.DataFrame({"A": idx - pd.Timedelta(minutes=1)}, index=idx)
    with pytest.raises(ValueError, match="New York session date"):
        membership_at_close(member, known)


def test_shanghai_early_local_month_boundary_cannot_create_early_signal():
    ny = pd.DatetimeIndex(["2023-01-30 16:00", "2023-01-31 16:00", "2023-02-01 16:00"],
                          tz="America/New_York")
    idx = ny.tz_convert("Asia/Shanghai")
    prices = pd.DataFrame({"A": [100.] * 3, "B": [100.] * 3}, index=idx)
    scores = pd.DataFrame({"A": [1.] * 3, "B": [-1.] * 3}, index=idx)
    eligible = pd.DataFrame(True, index=idx, columns=prices.columns)
    with pytest.raises(ValueError, match="month-end"):
        replay_cash_account(prices, prices, scores, eligible, [idx[0]],
                            confirmed_no_corporate_actions_or_delistings=True)
    result = replay_cash_account(prices, prices, scores, eligible, [idx[1]],
                                 confirmed_no_corporate_actions_or_delistings=True)
    assert result.selections[idx[1]] == ("A",)


def test_utc_midnight_date_labels_remain_valid_in_standalone_replay():
    idx = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01"], tz="UTC")
    prices = pd.DataFrame({"A": [100.] * 3, "B": [100.] * 3}, index=idx)
    scores = pd.DataFrame({"A": [1.] * 3, "B": [-1.] * 3}, index=idx)
    eligible = pd.DataFrame(True, index=idx, columns=prices.columns)
    result = replay_cash_account(prices, prices, scores, eligible, [idx[1]],
                                 confirmed_no_corporate_actions_or_delistings=True)
    assert result.selections[idx[1]] == ("A",)


def test_explicit_actual_midnight_close_disambiguates_from_date_label():
    # In Dubai a 16:00 New York summer close is exactly local midnight on
    # the following date; explicit close instants resolve the ambiguity.
    ny = pd.DatetimeIndex(["2023-07-28 16:00", "2023-07-31 16:00", "2023-08-01 16:00"],
                          tz="America/New_York")
    idx = ny.tz_convert("Asia/Dubai")
    assert all(stamp == stamp.normalize() for stamp in idx)
    prices = pd.DataFrame({"A": [100.] * 3, "B": [100.] * 3}, index=idx)
    scores = pd.DataFrame({"A": [1.] * 3, "B": [-1.] * 3}, index=idx)
    eligible = pd.DataFrame(True, index=idx, columns=prices.columns)
    result = replay_cash_account(prices, prices, scores, eligible, [idx[1]],
                                 confirmed_no_corporate_actions_or_delistings=True,
                                 session_close_at=pd.Series(idx, index=idx))
    assert result.selections[idx[1]] == ("A",)


def generate(timezone):
    xcals = pytest.importorskip("exchange_calendars")
    if version("exchange_calendars") != "4.13.2":
        pytest.skip("pinned XNYS reference required")
    schedule = xcals.get_calendar("XNYS", start="2004-01-01", end="2006-01-03").schedule
    idx = pd.DatetimeIndex(schedule["close"]).tz_convert(timezone)
    opening = pd.Series(pd.DatetimeIndex(schedule["open"]).tz_convert(timezone), index=idx)
    check_xnys_calendar(idx, opening, start="2004-01-01", end="2006-01-03")
    local = idx.tz_convert("America/New_York")
    assert local[local.date == pd.Timestamp("2005-11-25").date()][0].hour == 13
    assert opening.loc[idx[local.date == pd.Timestamp("2005-04-01").date()][0]].tz_convert("America/New_York").utcoffset().total_seconds() == -5 * 3600
    assert opening.loc[idx[local.date == pd.Timestamp("2005-04-04").date()][0]].tz_convert("America/New_York").utcoffset().total_seconds() == -4 * 3600
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"A": 100 * np.exp(t * .0001), "B": 100 * np.exp(t * .0002),
                             "C": 100 * np.exp(t * .0003)}, index=idx)
    raw = adjusted.copy()
    membership = pd.DataFrame(True, index=idx, columns=raw.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in raw.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=membership_at_close(membership, known).eligible)
    signals = [idx[i] for i in range(len(idx) - 1) if local[i].year == 2005
               and (local[i].year, local[i].month) != (local[i + 1].year, local[i + 1].month)]
    assert len(signals) == 12
    dividend_day = idx[local.date == pd.Timestamp("2005-04-04").date()][0]
    split_day = idx[local.date == pd.Timestamp("2005-12-01").date()][0]
    raw.loc[split_day:, "C"] /= 2
    prior_dividend = idx[idx.get_loc(dividend_day) - 1]
    prior_split = idx[idx.get_loc(split_day) - 1]
    dividend = CorporateAction("C", "cash_dividend", dividend_day, prior_dividend, 2.,
                               pd.Timestamp("2005-04-08", tz="America/New_York"),
                               pay_available_at=pd.Timestamp("2005-04-08 10:00", tz="America/New_York"))
    split = CorporateAction("C", "split", split_day, prior_split, 2.)
    actions = [dividend, split]
    close_times = pd.Series(idx, index=idx)
    accounts = []
    for benchmark in (False, True):
        result = replay_cash_account(raw, raw, scores, membership, signals, corporate_actions=actions,
                                     confirmed_complete_corporate_actions=True, benchmark=benchmark,
                                     session_open_at=opening, session_close_at=close_times)
        assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                            raw, raw, opening, close_times, result.stock_receivables)["arithmetic"] == "pass"
        assert audit_strategy(adjusted, raw, raw, membership, known, scores, result.daily,
                              result.positions, result.orders, result.selections, result.events,
                              pd.DataFrame([asdict(a) for a in actions]), benchmark=benchmark,
                              stock_receivables=result.stock_receivables)["strategy_conformance"] == "pass"
        assert (result.events.kind == "cash_payment").any()
        assert (result.events.kind == "split").any()
        accounts.append(result)
    return accounts


def normalize(result):
    frames = []
    for frame in (result.daily, result.positions, result.stock_receivables):
        frame = frame.copy()
        frame.index = frame.index.tz_convert("UTC")
        frames.append(frame)
    orders = result.orders.copy()
    orders["date"] = pd.to_datetime(orders.date, utc=True)
    frames.append(orders)
    events = result.events.copy()
    for field in ("date", "known_at", "pay_date", "pay_available_at", "stock_available_at"):
        events[field] = pd.to_datetime(events[field], utc=True)
    frames.append(events)
    selections = {date.tz_convert("UTC"): names for date, names in result.selections.items()}
    return frames, selections


def test_month_ends_events_early_close_and_dst_are_timezone_invariant():
    reference = [normalize(account) for account in generate("America/New_York")]
    for timezone in ("UTC", "Asia/Shanghai"):
        actual = [normalize(account) for account in generate(timezone)]
        for (left_frames, left_selections), (right_frames, right_selections) in zip(reference, actual):
            assert left_selections == right_selections
            for left, right in zip(left_frames, right_frames):
                pd.testing.assert_frame_equal(left, right)
