"""Local native inputs for Cboe spot VIX; no signals or account returns.

The daily file is a current historical vintage, not an authenticated historical
feed. We model availability at 17:15 New York (16:15 dissemination plus one
hour). Cash-equity research uses only the immediately preceding XNYS session;
additional Cboe rows on equity holidays remain source evidence, not equity bars.
"""
from __future__ import annotations

import hashlib
import io
import re

import exchange_calendars as xcals
import numpy as np
import pandas as pd

FIELDS = ("OPEN", "HIGH", "LOW", "CLOSE")


def _calendar(sessions):
    if (not isinstance(sessions, pd.DatetimeIndex) or sessions.empty
            or sessions.tz is not None or sessions.hasnans
            or not sessions.is_unique or not sessions.is_monotonic_increasing
            or not sessions.equals(sessions.normalize())):
        raise ValueError("Ordered unique naive XNYS date labels required")
    calendar = xcals.get_calendar(
        "XNYS", start=sessions[0] - pd.Timedelta(days=14),
        end=sessions[-1] + pd.Timedelta(days=14))
    if not sessions.equals(calendar.sessions_in_range(sessions[0], sessions[-1])):
        raise ValueError("Complete XNYS session grid required")
    return calendar


def _available_at(dates):
    # Localize after adding wall-clock time so DST cannot shift the hour.
    return (dates + pd.Timedelta(hours=17, minutes=15)).tz_localize(
        "America/New_York").tz_convert("UTC")


def cboe_vix_session_inputs(body, sessions, *, source_sha256):
    """Validate immutable CSV bytes and retain explicit unknown observations.

    Missing/nonfinite/nonpositive/inconsistent selected OHLC is unknown for
    that session. No padding, inferred high/low, holiday return or stale carry.
    Changes also require the immediately prior observed equity-session close.
    This function computes no RSI, entry rule, Registry factor or return label.
    """
    _calendar(sessions)
    if (not isinstance(body, bytes) or not body
            or not isinstance(source_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", source_sha256) is None
            or hashlib.sha256(body).hexdigest() != source_sha256):
        raise ValueError("Matching nonempty source bytes and SHA256 required")
    raw = pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False)
    if list(raw.columns) != ["DATE", *FIELDS] or raw.empty:
        raise ValueError("Exact nonempty Cboe DATE/OPEN/HIGH/LOW/CLOSE schema required")
    if not raw.DATE.str.fullmatch(r"\d{2}/\d{2}/\d{4}").all():
        raise ValueError("Exact Cboe month/day/year dates required")
    dates = pd.DatetimeIndex(pd.to_datetime(raw.pop("DATE"), format="%m/%d/%Y"))
    if dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Unique ordered source dates required")
    raw.index = dates
    numbers = raw.apply(pd.to_numeric, errors="coerce").astype(float)
    finite_positive = pd.Series(
        (np.isfinite(numbers.to_numpy()) & (numbers.to_numpy() > 0)).all(axis=1),
        index=dates)
    ordered = ((numbers.HIGH >= numbers.max(axis=1))
               & (numbers.LOW <= numbers.min(axis=1)))
    valid = finite_positive & ordered
    frame = numbers.reindex(sessions).copy()
    known = valid.reindex(sessions, fill_value=False)
    present = sessions.isin(dates)
    frame.loc[~known, :] = np.nan
    frame.columns = ["vix_" + name.lower() for name in FIELDS]
    frame["observation_known"] = known.to_numpy()
    frame["reason"] = np.where(~present, "missing_source_day",
                                np.where(known, "known", "invalid_source_ohlc"))
    frame["available_at"] = _available_at(sessions)
    frame["vix_previous_close"] = frame.vix_close.shift(1)
    frame["vix_change1"] = frame.vix_close / frame.vix_previous_close - 1
    frame.attrs["source_sha256"] = source_sha256
    return dict(data=frame, audit=dict(
        source_sha256=source_sha256, raw_rows=len(raw), selected_sessions=len(sessions),
        known_sessions=int(known.sum()), missing_sessions=int((~present).sum()),
        invalid_selected_sessions=int((present & ~known).sum()),
        invalid_source_rows=int((~valid).sum()),
        excluded_non_xnys_rows_in_range=int(
            ((dates >= sessions[0]) & (dates <= sessions[-1]) & ~dates.isin(sessions)).sum()),
        availability_contract="17:15 America/New_York modeled; not historical first-seen",
        historical_feed_vintage_certified=False, tradable_instrument=False))


def vix_inputs_at_open(prepared, execution_sessions):
    """Exact previous-XNYS-session observations available before native open.

    Target labels remain naive dates as required by the native daily engine;
    admission compares real timezone-aware XNYS opens, including DST. Missing
    yesterday never falls back to older VIX. The execution day's OHLC is unused.
    """
    calendar = _calendar(execution_sessions)
    if not isinstance(prepared, pd.DataFrame):
        raise ValueError("Prepared native VIX table required")
    _calendar(prepared.index)
    required = {"vix_" + field.lower() for field in FIELDS} | {
        "available_at", "observation_known", "reason", "vix_previous_close", "vix_change1"}
    if not required <= set(prepared.columns):
        raise ValueError("Prepared native VIX columns required")
    if not pd.api.types.is_bool_dtype(prepared.observation_known):
        raise ValueError("Explicit boolean observation knowledge required")
    # Reject a modified availability clock instead of silently admitting it.
    expected = pd.Series(_available_at(prepared.index), index=prepared.index)
    if not prepared.available_at.equals(expected):
        raise ValueError("Modeled timezone-aware VIX availability clocks required")
    prior = pd.DatetimeIndex([calendar.previous_session(day) for day in execution_sessions])
    result = prepared.reindex(prior).copy()
    result.index = execution_sessions
    result["source_session"] = prior
    result["execution_at"] = calendar.schedule.open.reindex(execution_sessions)
    admitted = (result.observation_known.eq(True)
                & result.available_at.notna()
                & (result.available_at <= result.execution_at))
    numeric = [name for name in required if name.startswith("vix_")]
    result.loc[~admitted, numeric] = np.nan
    result["observation_known"] = admitted
    result.loc[~prior.isin(prepared.index), "reason"] = "missing_preceding_session"
    result["source_sha256"] = prepared.attrs.get("source_sha256")
    return result
