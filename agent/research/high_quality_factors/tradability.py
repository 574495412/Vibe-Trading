"""Build a fail-closed opening-price view from timestamped trade-status data.

This function checks the supplied observations' internal timing and alignment;
it does not establish source completeness, identity, price accuracy, liquidity,
or that a broker could actually fill an order. Use its output at execution
time only: the next session's status must never filter the previous close's
signal, universe or order request.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TradabilityView:
    """Aligned execution-only prices, eligibility mask and exclusion reasons."""

    masked_open: pd.DataFrame
    can_execute: pd.DataFrame
    reason: pd.DataFrame


def opens_as_known_at_session(
    opens: pd.DataFrame,
    status: pd.DataFrame,
    known_at: pd.DataFrame,
    session_open_at: pd.Series,
) -> TradabilityView:
    """Mask openings unless a valid price is explicitly allowed in time.

    Frames share an ordered timezone-aware session index and nonempty, unique
    security labels. Status is one of ``allowed``, ``blocked``, ``unknown``
    or missing. Nonmissing known timestamps must carry a timezone; a status is
    actionable only when its own timestamp is no later than that session's
    opening time. Explicit unknown and missing statuses both deny execution.
    The aligned opening instants must be sorted, unique, timezone-aware and on
    the same New York session date as their labels. Caller must separately
    validate those instants against the applicable exchange calendar.

    Reasons, in priority order, are ``status_unknown``, ``known_at_missing``,
    ``known_after_open``, ``blocked``, ``invalid_open`` and ``allowed``.
    The output's ``masked_open`` is the original positive finite opening price
    only for the final category, otherwise NaN. A ``blocked`` status first
    known after opening is reported as late, not backdated as a known halt.
    """
    if any(not isinstance(frame, pd.DataFrame) for frame in (opens, status, known_at)):
        raise ValueError("opens, status and known_at must be DataFrames")
    idx, ids = opens.index, opens.columns
    if (not isinstance(idx, pd.DatetimeIndex) or not len(idx) or idx.tz is None
            or idx.hasnans or not idx.is_unique or not idx.is_monotonic_increasing):
        raise ValueError("session labels must be sorted unique timezone-aware timestamps")
    if len(set(idx.tz_convert("America/New_York").date)) != len(idx):
        raise ValueError("there must be at most one label per New York session date")
    if not ids.is_unique or ids.hasnans or not len(ids):
        raise ValueError("security labels must be nonempty and unique")
    if any(not frame.index.equals(idx) or not frame.columns.equals(ids) for frame in (status, known_at)):
        raise ValueError("all panels must have exactly aligned sessions and securities")
    if not isinstance(session_open_at, pd.Series) or not session_open_at.index.equals(idx):
        raise ValueError("session_open_at must align exactly with the session labels")
    try:
        timestamps = pd.DatetimeIndex(session_open_at)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("session openings must be valid timezone-aware instants") from exc
    if (timestamps.tz is None or timestamps.hasnans or not timestamps.is_unique
            or not timestamps.is_monotonic_increasing):
        raise ValueError("session openings must be sorted, unique and timezone-aware")
    if not np.array_equal(timestamps.tz_convert("America/New_York").date,
                          idx.tz_convert("America/New_York").date):
        raise ValueError("session openings must have the same New York date as their labels")
    if any(pd.api.types.is_bool_dtype(dtype) or pd.api.types.is_complex_dtype(dtype)
           or not pd.api.types.is_numeric_dtype(dtype) for dtype in opens.dtypes):
        raise ValueError("opening prices must use real numeric, non-boolean dtypes")
    try:
        price = opens.astype(float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("opening prices must be numeric or missing") from exc

    masked_by_id, executable_by_id, reason_by_id = {}, {}, {}
    for security in ids:
        masked = np.full(len(idx), np.nan, dtype=float)
        executable = np.zeros(len(idx), dtype=bool)
        reasons = np.full(len(idx), "status_unknown", dtype=object)
        for i, (raw_state, raw_known, value) in enumerate(
            zip(status[security], known_at[security], price[security])
        ):
            if pd.isna(raw_state):
                state = "unknown"
            elif not isinstance(raw_state, str) or raw_state not in {"allowed", "blocked", "unknown"}:
                raise ValueError("status values must be allowed, blocked, unknown or missing")
            else:
                state = raw_state
            if not pd.isna(raw_known):
                try:
                    timestamp = pd.Timestamp(raw_known)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("known_at values must be timezone-aware instants") from exc
                if pd.isna(timestamp) or timestamp.tz is None:
                    raise ValueError("known_at values must be timezone-aware instants")
            else:
                timestamp = None
            if state == "unknown":
                continue
            if timestamp is None:
                reasons[i] = "known_at_missing"
            elif timestamp > timestamps[i]:
                reasons[i] = "known_after_open"
            elif state == "blocked":
                reasons[i] = "blocked"
            elif not np.isfinite(value) or value <= 0:
                reasons[i] = "invalid_open"
            else:
                reasons[i] = "allowed"
                executable[i] = True
                masked[i] = value
        masked_by_id[security] = masked
        executable_by_id[security] = executable
        reason_by_id[security] = reasons
    return TradabilityView(
        masked_open=pd.DataFrame(masked_by_id, index=idx),
        can_execute=pd.DataFrame(executable_by_id, index=idx),
        reason=pd.DataFrame(reason_by_id, index=idx),
    )
