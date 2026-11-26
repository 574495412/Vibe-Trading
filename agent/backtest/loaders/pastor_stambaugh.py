"""Author-file admission for liquidity innovations, not stock beta or NAV.

Current author files do not establish historical dissemination. A historical
availability clock must be supplied separately; no clock or observation fill
is inferred from an observation date or the annual filename.
"""
from datetime import datetime
import hashlib
from pathlib import Path
import re

import numpy as np
import pandas as pd


def read_liquidity_author_file(path, *, expected_sha256):
    raw = Path(path).read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", str(expected_sha256)) or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Exact captured liquidity source SHA256 required")
    lines = raw.decode("utf-8-sig").splitlines()
    headers = [line for line in lines if line.startswith("%")]
    joined = "\n".join(headers)
    dates = re.findall(r"UPDATED THROUGH ([A-Z]{3} [0-9]{4})", joined)
    required = [
        "% Column 1: Month",
        "% Column 2: Levels of aggregated liquidity (Figure 1 in the paper)",
        "% Column 3: Innovations in aggregated liquidity (non-traded liquidity factor; equation(8); the main series)",
        "% Column 4: Traded liquidity factor (LIQ_V, 10-1 portfolio return)",
    ]
    if len(dates) != 1 or any(line not in headers for line in required):
        raise ValueError("Explicit author series identity and update month required")
    through = pd.Period(datetime.strptime(dates[0], "%b %Y"), freq="M")
    rows = [line.split() for line in lines if line.strip() and not line.startswith("%")]
    if not rows or any(len(row) != 4 or not re.fullmatch(r"[0-9]{6}", row[0]) for row in rows):
        raise ValueError("Exactly four author-file columns required")
    try:
        months = pd.PeriodIndex([datetime.strptime(row[0], "%Y%m") for row in rows], freq="M")
        values = np.asarray([row[1:] for row in rows], dtype=float)
    except (ValueError, TypeError) as error:
        raise ValueError("Valid monthly dates and numeric source values required") from error
    if (not months.is_unique or not months.is_monotonic_increasing
            or not months.equals(pd.period_range(months[0], through, freq="M"))):
        raise ValueError("Unique complete calendar through declared update month required")
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite values must not masquerade as author sentinels")
    frame = pd.DataFrame(values, index=months, columns=["aggregate_level", "innovation", "traded_return"])
    frame = frame.mask(frame.eq(-99))
    return dict(
        monthly=frame, declared_through=str(through), source_sha256=expected_sha256,
        source_units="author_raw_no_percent_conversion", source_path=str(Path(path).resolve()),
        historical_first_seen_certified=False, headers=headers,
    )


def liquidity_window_admission(source, *, decision_month, asof, available_at=None):
    """Check exact latest observation and the60-month/min36innovation support.

    This admits only the innovation input. It does not certify36 joint stock/
    FF3 observations, regression rank, beta, or any investment return. An old
    file is never carried forward across a missing decision month.
    """
    now = pd.Timestamp(asof)
    if pd.isna(now) or now.tzinfo is None:
        raise ValueError("Explicit timezone-aware decision clock required")
    month = pd.Period(decision_month, freq="M")
    if month > now.tz_convert("America/New_York").to_period("M"):
        raise ValueError("Observation month cannot follow the decision clock")
    grid = pd.period_range(month - 59, month, freq="M")
    frame = source["monthly"]
    if not isinstance(frame.index, pd.PeriodIndex) or frame.index.freqstr != "M":
        raise ValueError("Native parsed monthly liquidity source required")
    window = frame.reindex(grid)
    end_present = month in frame.index and pd.notna(window.at[month, "innovation"])
    n = int(window.innovation.notna().sum())
    reason = None
    if available_at is None:
        reason = "unknown_historical_availability"
    else:
        known = pd.Timestamp(available_at)
        if pd.isna(known) or known.tzinfo is None:
            raise ValueError("Source availability clock must be timezone-aware")
        if known > now:
            reason = "source_not_yet_available"
    if reason is None and not end_present:
        reason = "missing_exact_decision_month_innovation"
    if reason is None and n < 36:
        reason = "fewer_than36finite_innovations"
    return dict(
        status="KNOWN_INPUT_ONLY" if reason is None else "UNKNOWN", reason=reason,
        decision_month=str(month), exact_observation_month_present=bool(end_present),
        finite_innovations_in60_calendar_months=n,
        input_observation_coverage_sufficient=bool(end_present and n >= 36),
        availability_is_caller_supplied=True,
        source_historical_first_seen_certified=source["historical_first_seen_certified"],
        window=window if reason is None else None,
    )
