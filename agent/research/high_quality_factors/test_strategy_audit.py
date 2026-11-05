"""Corruption checks against independently reconstructed synthetic orders."""

from copy import deepcopy
from dataclasses import asdict

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


@pytest.fixture(scope="module")
def sample():
    idx = pd.date_range("2004-01-01 16:00", "2005-06-06 16:00", freq="B", tz="America/New_York")
    time = np.arange(len(idx))
    adjusted = pd.DataFrame({"A": 100 * np.exp(time * .0001),
                             "B": 100 * np.exp(time * .0002),
                             "C": 100 * np.exp(time * .0003)}, index=idx)
    raw_close = adjusted.copy()
    raw_open = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    score = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx)-1) if 2005 <= idx[i].year <= 2025
               and (idx[i].year, idx[i].month) != (idx[i+1].year, idx[i+1].month)]
    results = {
        side: replay_cash_account(raw_open, raw_close, score, member, signals,
                                  confirmed_no_corporate_actions_or_delistings=True, benchmark=side)
        for side in (False, True)
    }
    actions = pd.DataFrame(columns=["effective_date", "id", "kind", "value", "known_at",
                                    "pay_date", "pay_available_at", "currency"])
    return adjusted, raw_open, raw_close, member, known, score, actions, results, signals


def _audit(sample, result, *, score=None, member=None, actions=None, benchmark=False):
    adjusted, raw_open, raw_close, original_member, known, original_score, original_actions, _, _ = sample
    return audit_strategy(adjusted, raw_open, raw_close,
                          original_member if member is None else member, known,
                          original_score if score is None else score,
                          result.daily, result.positions, result.orders, result.selections,
                          result.events, original_actions if actions is None else actions,
                          benchmark=benchmark)


@pytest.mark.parametrize("benchmark", [False, True])
def test_independently_reconstructs_signals_selections_and_orders(sample, benchmark):
    result = _audit(sample, sample[7][benchmark], benchmark=benchmark)
    assert result["strategy_conformance"] == "pass"
    assert result["orders_checked"] > 0
    assert result["source_completeness"] == "unknown"
    assert result["ledger_arithmetic"] == "requires_separate_audit"


def test_rejects_lookahead_or_altered_signal(sample):
    score = sample[5].copy()
    date = next(d for d in sample[-1] if score.loc[d].notna().all())
    score.at[date, "C"] += .1
    with pytest.raises(ValueError, match="signal score"):
        _audit(sample, sample[7][False], score=score)


def test_rejects_wrong_or_missing_selection(sample):
    result = deepcopy(sample[7][False])
    date = next(d for d, chosen in result.selections.items() if chosen is not None)
    result.selections[date] = ("A",)
    with pytest.raises(ValueError, match="selection"):
        _audit(sample, result)
    del result.selections[date]
    with pytest.raises(ValueError, match="missing or extra signal"):
        _audit(sample, result)


@pytest.mark.parametrize("change,match", [
    ("omit", "missing, extra or mistimed"),
    ("date", "missing, extra or mistimed"),
    ("request", "requested shares"),
    ("fill", "filled shares"),
    ("price", "execution price"),
    ("fee", "order fee"),
    ("status", "order status"),
])
def test_rejects_order_omissions_and_tampering(sample, change, match):
    result = deepcopy(sample[7][False])
    if change == "omit":
        result.orders = result.orders.iloc[1:].copy()
    elif change == "date":
        result.orders.loc[0, "date"] = sample[0].index[1]
    elif change == "request":
        result.orders.loc[0, "requested_shares"] += 1
    elif change == "fill":
        result.orders.loc[0, "filled_shares"] += 1
    elif change == "price":
        result.orders.loc[0, "price"] += 1
    elif change == "fee":
        result.orders.loc[0, "fee"] += 1
    else:
        result.orders.loc[0, "status"] = "unfilled"
    with pytest.raises(ValueError, match=match):
        _audit(sample, result)


def test_missing_open_is_an_unfilled_order_not_an_exclusion(sample):
    adjusted, raw_open, raw_close, member, known, score, actions, _, signals = sample
    opens = raw_open.copy()
    execute = adjusted.index[adjusted.index.get_loc(signals[0]) + 1]
    opens.at[execute, "C"] = np.nan
    result = replay_cash_account(opens, raw_close, score, member, signals,
                                 confirmed_no_corporate_actions_or_delistings=True)
    assert result.selections[signals[0]] == ("C",)
    assert result.orders.iloc[0].status == "unfilled"
    assert audit_strategy(adjusted, opens, raw_close, member, known, score, result.daily,
                          result.positions, result.orders, result.selections, result.events,
                          actions)["strategy_conformance"] == "pass"
    for invalid_fee in (-1e-8, 1e-8):
        altered = deepcopy(result)
        altered.orders.loc[0, "fee"] = invalid_fee
        with pytest.raises(ValueError, match="order fee"):
            audit_strategy(adjusted, opens, raw_close, member, known, score, altered.daily,
                           altered.positions, altered.orders, altered.selections, altered.events, actions)


def test_action_cancellation_and_original_action_completeness(sample):
    adjusted, raw_open, raw_close, member, known, score, _, _, signals = sample
    now = signals[0]
    execute = adjusted.index[adjusted.index.get_loc(now) + 1]
    opens, closes = raw_open.copy(), raw_close.copy()
    opens.loc[execute:, "C"] /= 2
    closes.loc[execute:, "C"] /= 2
    local_dates = adjusted.index.normalize()
    open_times = pd.Series(local_dates + pd.Timedelta(hours=9, minutes=30), index=adjusted.index)
    close_times = pd.Series(adjusted.index, index=adjusted.index)
    action = CorporateAction("C", "split", execute, now, 2.)
    action_table = pd.DataFrame([asdict(action)])
    result = replay_cash_account(opens, closes, score, member, signals, corporate_actions=[action],
                                 confirmed_complete_corporate_actions=True, session_open_at=open_times,
                                 session_close_at=close_times)
    assert result.orders.iloc[0].status == "cancelled_event"
    assert audit_strategy(adjusted, opens, closes, member, known, score, result.daily,
                          result.positions, result.orders, result.selections, result.events,
                          action_table)["strategy_conformance"] == "pass"
    tampered = result.events.iloc[0:0]
    with pytest.raises(ValueError, match="source action"):
        audit_strategy(adjusted, opens, closes, member, known, score, result.daily,
                       result.positions, result.orders, result.selections, tampered, action_table)


def test_future_inputs_do_not_change_audited_prior_selections_or_orders(sample):
    adjusted, raw_open, raw_close, member, known, _, actions, results, signals = sample
    cutoff = pd.Timestamp("2005-04-01 16:00", tz=adjusted.index.tz)
    adjusted2, opens2, closes2, member2 = adjusted.copy(), raw_open.copy(), raw_close.copy(), member.copy()
    adjusted2.loc[cutoff:, "C"] *= 1.5
    opens2.loc[cutoff:, "C"] *= 1.5
    closes2.loc[cutoff:, "C"] *= 1.5
    member2.loc[cutoff:, "B"] = False
    score2 = momentum_252_21(adjusted2, eligible=member2)
    result2 = replay_cash_account(opens2, closes2, score2, member2, signals,
                                  confirmed_no_corporate_actions_or_delistings=True)
    assert audit_strategy(adjusted2, opens2, closes2, member2, known, score2, result2.daily,
                          result2.positions, result2.orders, result2.selections, result2.events,
                          actions)["strategy_conformance"] == "pass"
    original = results[False]
    assert {k: v for k, v in original.selections.items() if k < cutoff} == {
        k: v for k, v in result2.selections.items() if k < cutoff}
    pd.testing.assert_frame_equal(original.orders[original.orders.date < cutoff].reset_index(drop=True),
                                  result2.orders[result2.orders.date < cutoff].reset_index(drop=True))


def test_nonfinite_raw_price_fails_closed(sample):
    adjusted, opens, closes, member, known, score, actions, results, _ = sample
    bad = opens.copy()
    bad.iloc[-1, 0] = np.inf
    result = results[False]
    with pytest.raises(ValueError, match="positive finite or missing"):
        audit_strategy(adjusted, bad, closes, member, known, score, result.daily,
                       result.positions, result.orders, result.selections, result.events, actions)


def test_rejects_buy_before_sell_even_if_end_of_day_ledger_matches(sample):
    result = deepcopy(sample[7][True])
    date = next(day for day, rows in result.orders.groupby("date")
                if (rows.requested_shares < 0).any() and (rows.requested_shares > 0).any())
    rows = result.orders[result.orders.date == date].iloc[::-1]
    result.orders = pd.concat([result.orders[result.orders.date < date], rows,
                               result.orders[result.orders.date > date]], ignore_index=True)
    with pytest.raises(ValueError, match="sells must precede buys"):
        _audit(sample, result, benchmark=True)


def test_zero_calendar_signals_are_unknown_not_a_pass(sample):
    adjusted, raw_open, raw_close, member, known, score, actions, results, _ = sample
    keep = adjusted.index.year == 2004
    r = results[False]
    outcome = audit_strategy(adjusted.loc[keep], raw_open.loc[keep], raw_close.loc[keep],
                             member.loc[keep], known.loc[keep], score.loc[keep], r.daily.loc[keep],
                             r.positions.loc[keep], r.orders.iloc[0:0], {}, r.events, actions)
    assert outcome["strategy_conformance"] == "unknown"
    assert outcome["signal_dates"] == 0 and outcome["selected_signal_dates"] == 0


def test_all_undefined_cross_sections_are_unknown_not_a_pass(sample):
    adjusted, raw_open, raw_close, member, known, _, actions, _, signals = sample
    flat = adjusted * 0 + 100.
    scores = momentum_252_21(flat, eligible=member)
    r = replay_cash_account(raw_open, raw_close, scores, member, signals,
                            confirmed_no_corporate_actions_or_delistings=True)
    outcome = audit_strategy(flat, raw_open, raw_close, member, known, scores, r.daily,
                             r.positions, r.orders, r.selections, r.events, actions)
    assert outcome["strategy_conformance"] == "unknown"
    assert outcome["signal_dates"] == len(signals) and outcome["selected_signal_dates"] == 0


def test_overflowed_signal_is_undefined_and_independent_audit_does_not_crash(sample):
    adjusted, raw_open, raw_close, member, known, _, actions, _, signals = sample
    adjusted = adjusted.copy()
    date = signals[0]
    pos = adjusted.index.get_loc(date)
    adjusted.iloc[pos - 252] = [1., 1., 1.]
    adjusted.iloc[pos - 21] = [1e200, 2e200, 3e200]
    scores = momentum_252_21(adjusted, eligible=member)
    assert scores.loc[date].isna().all()
    replay = replay_cash_account(raw_open, raw_close, scores, member, signals,
                                 confirmed_no_corporate_actions_or_delistings=True)
    assert replay.selections[date] is None
    result = audit_strategy(adjusted, raw_open, raw_close, member, known, scores,
                            replay.daily, replay.positions, replay.orders,
                            replay.selections, replay.events, actions)
    assert result["strategy_conformance"] == "pass"
