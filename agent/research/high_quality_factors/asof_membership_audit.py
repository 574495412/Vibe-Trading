"""Independent signal-time reconstruction of supplied membership decisions.

This checks a derived mask against supplied observations; it cannot establish
security identity, historical membership completeness, or that timestamps and
data vintages were actually available as claimed.
"""

from collections import Counter

import pandas as pd


def audit_asof_membership(membership, known_at, signal_dates, eligible, reasons):
    """Verify every signal×ID decision, including eligible names omitted from scores.

    Input panels share an exact timezone-aware session-close calendar. The
    original member observation may be True, False or missing. A nonmissing
    observation is usable only with an explicit timezone-aware availability no
    later than that session close. A missing member remains unknown regardless
    of its timestamp; late or missing availability is not treated as a proven
    nonmember. Only the explicitly supplied signal rows are independently
    checked; source history and calendar completeness require separate proof.
    """
    if not all(isinstance(frame, pd.DataFrame) for frame in (membership, known_at, eligible, reasons)):
        raise ValueError("membership, availability, eligibility and reasons must be DataFrames")
    calendar, ids = membership.index, membership.columns
    if (not isinstance(calendar, pd.DatetimeIndex) or calendar.tz is None or not len(calendar)
            or calendar.hasnans or not calendar.is_unique or not calendar.is_monotonic_increasing
            or len(set(calendar.tz_convert("America/New_York").date)) != len(calendar)
            or not ids.is_unique or not len(ids) or any(not isinstance(x, str) or not x for x in ids)):
        raise ValueError("invalid calendar or permanent IDs")
    if any(not table.index.equals(calendar) or not table.columns.equals(ids)
           for table in (known_at, eligible, reasons)):
        raise ValueError("membership audit panels must align exactly")
    if (not all(pd.api.types.is_bool_dtype(dtype) for dtype in membership.dtypes)
            or not all(pd.api.types.is_bool_dtype(dtype) for dtype in eligible.dtypes)
            or eligible.isna().to_numpy().any()):
        raise ValueError("membership and explicit eligibility must be Boolean")
    if not isinstance(signal_dates, list):
        raise ValueError("signal_dates must be an ordered list")
    signals = []
    for value in signal_dates:
        try:
            signal = pd.Timestamp(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid signal date") from exc
        if pd.isna(signal) or signal.tz is None or signal not in calendar:
            raise ValueError("signal dates must be timezone-aware sessions")
        signals.append(calendar[calendar.get_loc(signal)])
    if len(set(signals)) != len(signals) or signals != sorted(signals):
        raise ValueError("signal dates must be unique and ordered")
    counts = Counter()
    for signal in signals:
        for name in ids:
            member, available = membership.at[signal, name], known_at.at[signal, name]
            if pd.isna(member):
                reason = "unknown_membership"
            elif pd.isna(available):
                reason = "missing_known_at"
            else:
                try:
                    timestamp = pd.Timestamp(available)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("membership availability must be a timezone-aware instant") from exc
                if pd.isna(timestamp) or timestamp.tz is None:
                    raise ValueError("membership availability must be a timezone-aware instant")
                if timestamp > signal:
                    reason = "known_after_close"
                else:
                    reason = "known_member" if bool(member) else "known_nonmember"
            expected = reason == "known_member"
            if bool(eligible.at[signal, name]) != expected:
                raise ValueError(f"membership audit mismatch: eligibility {signal} {name}")
            observed_reason = reasons.at[signal, name]
            if not isinstance(observed_reason, str) or observed_reason != reason:
                raise ValueError(f"membership audit mismatch: reason {signal} {name}")
            counts[reason] += 1
    return {"membership_conformance": "pass" if signals else "unknown",
            "signal_dates_checked": len(signals), "cells_checked": len(signals) * len(ids),
            "reason_counts": dict(sorted(counts.items())), "source_completeness": "unknown",
            "availability_timestamps": "unverified", "calendar_completeness": "unknown"}
