"""Causal dividend features using the native entitlement valuation contract.

Local research extension, not an executable account or a standard ex-date
reinvestment total-return index. Fractional feature units reinvest only released
cash at the next observed usable session open. Native strategy accounts retain
ownership of orders, board lots, capacity, settlement, fees and net performance.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
import math

import numpy as np
import pandas as pd

from backtest.engines.timed_dividends import TimedDividends


@dataclass(frozen=True)
class DividendIndexResult:
    """Economic feature, segment identities and inspectable state changes."""

    values: pd.Series
    segments: pd.Series
    journal: pd.DataFrame
    censoring: list[dict]


@dataclass(frozen=True)
class DividendLabelResult:
    """Close-to-close holding labels, never a compounded account result."""

    values: pd.Series
    censoring: list[dict]


def _inputs(frame, symbol, events, fx_observations, non_dividend_events, max_fx_age_days):
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("dividend features require an explicit symbol")
    if (not isinstance(frame, pd.DataFrame) or frame.empty
            or not isinstance(frame.index, pd.DatetimeIndex)
            or not frame.index.is_unique or not frame.index.is_monotonic_increasing
            or frame.index.tz is not None or not frame.index.equals(frame.index.normalize())
            or not frame.columns.is_unique or not {"open", "close"}.issubset(frame.columns)):
        raise ValueError("dividend features require unique sorted naive daily open/close bars")
    prices = frame[["open", "close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or not (prices > 0).all():
        raise ValueError("dividend feature prices must be finite, positive and complete")
    if not isinstance(events, list) or any(not isinstance(e, dict) or e.get("symbol") != symbol or e.get("kind") != "dividend" for e in events):
        raise ValueError("dividend feature events must be a list of this symbol's dividend contracts")
    book = TimedDividends(events, fx_observations, max_age_days=max_fx_age_days)
    dividends = sorted(book.events.values(), key=lambda e: (e["date"], e["dividend_id"]))
    others = []
    for e in non_dividend_events:
        if (not isinstance(e, dict) or e.get("symbol") != symbol or not e.get("kind")
                or e["kind"] == "dividend" or not isinstance(e.get("source"), str) or not e["source"].strip()):
            raise ValueError("other corporate actions require this symbol, kind and source")
        day = e.get("date")
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError("other corporate actions require ISO dates")
        others.append(dict(e))
    others.sort(key=lambda e: e["date"])
    return book, dividends, others


def causal_cash_reinvestment_index(
    frame: pd.DataFrame, *, symbol: str, events: list[dict], fx_observations: list[dict],
    non_dividend_events=(), max_fx_age_days: int = 14, base_value: float = 100.0,
    unsupported_policy: str = "raise",
) -> DividendIndexResult:
    """Build a point-in-time stock-plus-earned-claim feature on actual sessions.

    Start by acquiring fractional feature units at the first observation close.
    Claims from that date or earlier are not inherited. Existing units earn new
    entitlements before any released cash is reinvested at today's open. The
    native TimedDividends owner determines marks, availability and final FX.

    Non-dividend actions (including splits) are unsupported here. Default raises
    on the first encountered action. Explicit ``segment`` mode emits a missing
    observation and restarts at a later close. It discards the former segment's
    economic state solely for feature research; it cannot close real holdings or
    resolve an unsupported native account action. Use history_window_mask before
    passing rolling factors to factor_analysis or a SignalEngine.
    """
    if unsupported_policy not in {"raise", "segment"}:
        raise ValueError("unsupported feature action policy must be raise or segment")
    if isinstance(base_value, bool) or not isinstance(base_value, (int, float)) or not math.isfinite(base_value) or base_value <= 0:
        raise ValueError("dividend index base value must be finite and positive")
    book, dividends, others = _inputs(frame, symbol, events, fx_observations, non_dividend_events, max_fx_age_days)
    days = [str(d.date()) for d in frame.index]
    dividend_days = [e["date"] for e in dividends]
    cursor = bisect_right(dividend_days, days[0])
    other_cursor = bisect_right([e["date"] for e in others], days[0])
    shares = None
    claims = []
    segment = 0
    values, segments, journal, censoring = [], [], [], []
    for stamp, day in zip(frame.index, days):
        due = []
        while other_cursor < len(others) and others[other_cursor]["date"] <= day:
            due.append(others[other_cursor])
            other_cursor += 1
        if due:
            if unsupported_policy == "raise":
                raise ValueError(f"UNSUPPORTED_DIVIDEND_FEATURE_ACTION:{symbol}:{due[0]['date']}:{due[0]['kind']}")
            censoring.extend({"symbol": symbol, "event_date": e["date"], "observed_session": day,
                              "kind": e["kind"], "source": e["source"], "reason": e.get("reason", "unsupported action"),
                              "account_action_is_resolved": False} for e in due)
            segment += 1
            shares, claims = None, []
            cursor = bisect_right(dividend_days, day)
            values.append(np.nan)
            segments.append(-1)
            journal.append({"date": day, "phase": "unsupported_segment_boundary", "segment": -1,
                            "feature_value": np.nan, "cash_reinvested": 0.0, "new_claims": [], "released_claims": []})
            continue
        if shares is None:
            shares = float(base_value) / float(frame.at[stamp, "close"])
            cursor = bisect_right(dividend_days, day)
            values.append(float(base_value))
            segments.append(segment)
            journal.append({"date": day, "phase": "initialize_at_close", "segment": segment,
                            "feature_value": float(base_value), "shares_before_reinvestment": shares,
                            "shares_after_reinvestment": shares, "unpaid_claim_value": 0.0,
                            "cash_reinvested": 0.0, "new_claims": [], "released_claims": []})
            continue
        before = shares
        earned = []
        while cursor < len(dividends) and dividends[cursor]["date"] <= day:
            e = dividends[cursor]
            claim = {"dividend_id": e["dividend_id"], "quantity": before}
            claims.append(claim)
            earned.append(dict(claim))
            cursor += 1
        unpaid, released, pending, cash = [], [], 0.0, 0.0
        for claim in claims:
            mark = book.mark(claim["dividend_id"], day)
            amount = claim["quantity"] * mark["net_hkd_per_share"]
            if mark["released"]:
                cash += amount
                released.append({**claim, "amount_hkd": amount})
            else:
                pending += amount
                unpaid.append(claim)
        claims = unpaid
        shares += cash / float(frame.at[stamp, "open"])
        wealth = shares * float(frame.at[stamp, "close"]) + pending
        if not math.isfinite(wealth) or wealth <= 0 or not math.isfinite(shares):
            raise ValueError(f"NONFINITE_DIVIDEND_FEATURE:{symbol}:{day}")
        values.append(wealth)
        segments.append(segment)
        journal.append({"date": day, "phase": "mark_and_reinvest_released_cash", "segment": segment,
                        "feature_value": wealth, "shares_before_reinvestment": before, "shares_after_reinvestment": shares,
                        "unpaid_claim_value": pending, "cash_reinvested": cash,
                        "new_claims": earned, "released_claims": released})
    return DividendIndexResult(pd.Series(values, index=frame.index, name=symbol),
                               pd.Series(segments, index=frame.index, name=symbol, dtype="int64"),
                               pd.DataFrame(journal).set_index("date"), censoring)


def history_window_mask(result: DividendIndexResult, lookback: int) -> pd.Series:
    """Require an entire factor lookback to belong to one supported segment."""
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 0:
        raise ValueError("dividend feature lookback must be a nonnegative integer")
    return (result.values.notna() & result.segments.ge(0)
            & result.segments.eq(result.segments.shift(lookback)))


def dividend_holding_labels(
    frame: pd.DataFrame, *, symbol: str, events: list[dict], fx_observations: list[dict],
    horizon: int, non_dividend_events=(), max_fx_age_days: int = 14,
) -> DividendLabelResult:
    """One-unit close-t to close-(t+h) stock-plus-earned-dividend labels.

    No reinvestment inside the window and no inheritance of earlier ex-date
    receivables. Earned dividends remain part of wealth after they are paid.
    Values use the native knowledge clock at the ending session. Missing future
    endpoints and windows touching unsupported actions stay missing. These are
    predictive labels for native factor_analysis, not executable net returns.
    """
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("dividend label horizon must be a positive integer")
    book, dividends, others = _inputs(frame, symbol, events, fx_observations, non_dividend_events, max_fx_age_days)
    days = [str(d.date()) for d in frame.index]
    event_days = [e["date"] for e in dividends]
    values = pd.Series(np.nan, index=frame.index, name=symbol)
    censored = []
    for i in range(max(0, len(frame)-horizon)):
        start, end = days[i], days[i+horizon]
        unsupported = [e for e in others if start < e["date"] <= end]
        if unsupported:
            censored.append({"symbol": symbol, "observation_date": start, "label_end_date": end,
                             "event_dates": [e["date"] for e in unsupported], "reason": "unsupported corporate-action window"})
            continue
        earned = dividends[bisect_right(event_days, start):bisect_right(event_days, end)]
        cash_and_claims = sum(book.mark(e["dividend_id"], end)["net_hkd_per_share"] for e in earned)
        value = (float(frame.iloc[i+horizon]["close"])+cash_and_claims)/float(frame.iloc[i]["close"])-1
        if not math.isfinite(value):
            raise ValueError(f"NONFINITE_DIVIDEND_LABEL:{symbol}:{start}:{end}")
        values.iloc[i] = value
    return DividendLabelResult(values, censored)
