"""Local historical-vintage admission for Caldara/Iacoviello daily GPR.

The author index is an input, not a replicated newspaper measurement or a
published trading strategy. Vintage day-end availability is a disclosed model,
not a certification of historical dissemination to an account.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path
import hashlib
import re
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd


def vintage_available_at(vintage: str) -> pd.Timestamp:
    day = datetime.strptime(vintage, "%Y-%m-%d").date()
    if day.isoformat() != vintage:
        raise ValueError("Canonical vintage date required")
    return pd.Timestamp(datetime.combine(day + timedelta(days=1), time(1), ZoneInfo("America/New_York")))


def select_gpr_vintage(vintages: list[str], decision_at: str) -> str | None:
    cutoff = pd.Timestamp(decision_at)
    if cutoff.tz is None:
        raise ValueError("Timezone-aware decision required")
    if vintages != sorted(set(vintages)):
        raise ValueError("Unique increasing vintage catalog required")
    admitted = [v for v in vintages if vintage_available_at(v) < cutoff]
    return admitted[-1] if admitted else None


def load_gpr_vintage(path: str | Path, *, vintage: str, expected_sha256: str) -> pd.DataFrame:
    path = Path(path)
    if path.name != "data_gpr_daily_recent_" + vintage.replace("-", "") + ".dta":
        raise ValueError("Exact original dated GPR file required")
    vintage_available_at(vintage)
    raw = path.read_bytes()
    if not 1000 <= len(raw) <= 8 * 1024**2 or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("Bounded pinned GPR source required")
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("GPR source hash mismatch")
    with pd.io.stata.StataReader(path, convert_categoricals=False) as reader:
        labels = reader.variable_labels()
        expected = {"DAY": "DAY", "N10D": "Number of articles (10 recent newspapers, 1985-)",
                    "GPRD": "Daily GPR (Index: 1985:2019=100)"}
        if any(labels.get(k) != v for k, v in expected.items()):
            raise ValueError("Recent daily GPR source identity/units mismatch")
        frame = reader.read()
    if not {"DAY", "date", "N10D", "GPRD"}.issubset(frame):
        raise ValueError("GPR required columns missing")
    dates = pd.to_datetime(frame["DAY"], format="%Y%m%d", errors="raise")
    if list(frame.DAY) != list(dates.dt.strftime("%Y%m%d")):
        raise ValueError("Canonical GPR observation dates required")
    if not pd.api.types.is_datetime64_any_dtype(frame.date) or not frame.date.equals(dates):
        raise ValueError("GPR duplicate source clocks disagree")
    if dates.empty or dates.iloc[0] != pd.Timestamp("1985-01-01") or dates.iloc[-1] > pd.Timestamp(vintage):
        raise ValueError("GPR observation range inconsistent with vintage")
    if list(dates) != list(pd.date_range(dates.iloc[0], dates.iloc[-1], freq="D")):
        raise ValueError("Complete unique ordered daily GPR grid required")
    # Preserve source float32 numbers exactly when widening to float64. Missing
    # observations stay missing; a bounded selected window decides usability.
    result = frame[["GPRD", "N10D"]].astype(float)
    result.index = pd.DatetimeIndex(dates)
    return result


def gpr_risk_states(snapshots: dict[str, pd.DataFrame], catalog: list[str], decisions: pd.DataFrame) -> pd.DataFrame:
    """30 complete days versus preceding365, ending before vintage day.

    Select from the complete catalog BEFORE checking source availability. A
    missing or invalid latest file never falls back to an older successful one.
    """
    if decisions.decision.duplicated().any():
        raise ValueError("Unique decisions required")
    rows = []
    for item in decisions.itertuples(index=False):
        cutoff = pd.Timestamp(item.decision_at)
        if cutoff.tz is None or cutoff.tz_convert("America/New_York").date().isoformat() != item.decision:
            raise ValueError("Exact timezone-aware original decision required")
        vintage = select_gpr_vintage(catalog, item.decision_at)
        row = dict(decision=item.decision, decision_at=cutoff.isoformat(), vintage_date=vintage,
                   state_known=False, risk_high=None, recent_mean=None, preceding_mean=None,
                   status="unknown_latest_vintage_unavailable", window_start=None, window_end=None)
        if vintage:
            available = vintage_available_at(vintage)
            row["available_at"] = available.tz_convert("UTC").isoformat()
            end = pd.Timestamp(vintage) - pd.Timedelta(days=1)
            start = end - pd.Timedelta(days=394)
            row.update(window_start=str(start.date()), window_end=str(end.date()))
            if (cutoff.tz_convert("America/New_York").date() - pd.Timestamp(vintage).date()).days > 14:
                row["status"] = "unknown_stale_vintage"
            elif vintage in snapshots:
                source = snapshots[vintage]
                if not isinstance(source.index, pd.DatetimeIndex) or source.index.tz is not None or source.index.has_duplicates or not source.index.is_monotonic_increasing:
                    raise ValueError("Unique ordered naive daily GPR input required")
                window = source.reindex(pd.date_range(start, end, freq="D"))[["GPRD", "N10D"]].to_numpy(dtype=float)
                if not np.isfinite(window).all() or (window[:, 0] < 0).any() or (window[:, 1] <= 0).any() or (window[:, 1] != np.floor(window[:, 1])).any():
                    row["status"] = "unknown_incomplete_or_invalid_window"
                else:
                    recent = float(window[-30:, 0].mean())
                    previous = float(window[:-30, 0].mean())
                    if previous <= 0:
                        row["status"] = "unknown_nonpositive_history"
                    else:
                        row.update(state_known=True, risk_high=recent > previous, recent_mean=recent,
                                   preceding_mean=previous, status="known")
        rows.append(row)
    return pd.DataFrame(rows)
