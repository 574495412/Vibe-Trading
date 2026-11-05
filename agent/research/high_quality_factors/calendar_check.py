"""Validate supplied daily open/close timestamps against a pinned XNYS calendar.

This is a reproducible calendar comparison, not exchange-source certification
or an audit of a particular stock's trading halt or fill eligibility. The
caller must independently verify the versioned reference and its intended
date range, and retain the returned receipt alongside the exact input dataset.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import re

import pandas as pd


_VERSION = "4.13.2"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def _dependency():
    try:
        module = importlib.import_module("exchange_calendars")
        version = importlib.metadata.version("exchange_calendars")
    except (ImportError, importlib.metadata.PackageNotFoundError) as exc:
        raise RuntimeError("pinned exchange_calendars is unavailable") from exc
    if version != _VERSION:
        raise RuntimeError(f"exchange_calendars {_VERSION} required; got {version}")
    return module


def _date(value: str) -> pd.Timestamp:
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        raise ValueError("window bounds must be explicit ISO calendar dates")
    try:
        return pd.Timestamp(value)
    except ValueError as exc:
        raise ValueError("window bounds must be valid ISO dates") from exc


def check_xnys_calendar(
    closes: pd.DatetimeIndex,
    opens: pd.Series,
    *,
    start: str,
    end: str,
) -> dict[str, str | int]:
    """Validate a complete window of XNYS session closes and corresponding opens.

    ``closes`` is an increasing, unique, timezone-aware DatetimeIndex of the
    *actual session close instants*. ``opens`` must be a Series of timezone-
    aware open instants indexed by those same close instants. The inclusive
    ``start`` and ``end`` are session-date bounds in YYYY-MM-DD form, not
    timestamps. The requested range must itself be checked against the frozen
    experiment; this function does not infer whether the caller omitted years.

    All instants, counts and session dates must match the pinned third-party
    calendar, including special closures and early closes. The returned digest
    is over the canonical UTC schedule for the explicit window. Missing package,
    unsupported version, duplicate/naive/missing timestamps and discrepancies
    fail closed. Calendar equality does not establish bars or data availability.
    """
    start_ts, end_ts = _date(start), _date(end)
    if start_ts > end_ts:
        raise ValueError("calendar start must not follow end")
    if not isinstance(closes, pd.DatetimeIndex) or closes.tz is None:
        raise ValueError("closes must be a timezone-aware DatetimeIndex")
    if not len(closes) or closes.hasnans or not closes.is_unique or not closes.is_monotonic_increasing:
        raise ValueError("closes must be nonempty, sorted, unique, and nonmissing")
    if not isinstance(opens, pd.Series) or not opens.index.equals(closes):
        raise ValueError("opens must be a Series indexed by the exact close instants")
    actual_opens = []
    for value in opens:
        try:
            t = pd.Timestamp(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("opens must contain valid timezone-aware timestamps") from exc
        if pd.isna(t) or t.tzinfo is None:
            raise ValueError("opens must contain valid timezone-aware timestamps")
        actual_opens.append(t.tz_convert("UTC"))

    reference = _dependency().get_calendar("XNYS", start=start, end=end).schedule
    if reference.empty:
        raise ValueError("calendar window contains no XNYS sessions")
    ref_open = pd.DatetimeIndex(reference["open"]).tz_convert("UTC")
    ref_close = pd.DatetimeIndex(reference["close"]).tz_convert("UTC")
    if not closes.tz_convert("UTC").equals(ref_close):
        raise ValueError("session dates or close instants do not match XNYS")
    if not pd.DatetimeIndex(actual_opens).equals(ref_open):
        raise ValueError("opening instants do not match XNYS")

    lines = [
        f"{day.date().isoformat()}|{opened.isoformat()}|{closed.isoformat()}\n"
        for day, opened, closed in zip(reference.index, ref_open, ref_close)
    ]
    digest = hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()
    return {
        "calendar": "XNYS",
        "reference": "exchange_calendars",
        "reference_version": _VERSION,
        "start": start,
        "end": end,
        "sessions": len(reference),
        "schedule_sha256": digest,
        "data_availability": "unknown",
        "exchange_source_verification": "not_established",
    }
