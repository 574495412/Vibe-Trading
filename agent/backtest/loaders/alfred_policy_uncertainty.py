"""Local native admission of historical US daily EPU snapshots from ALFRED.

This consumes the public download's exact requested vintage columns. It does
not reconstruct Baker/Bloom/Davis newspaper counts, infer intraday publication
or replace a missing snapshot with today's revised series.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path
import re
from zoneinfo import ZoneInfo
import zipfile

import numpy as np
import pandas as pd


def load_epu_vintage_archive(
    path: str | Path,
    *,
    expected_vintages: list[str],
    observation_start: str,
    observation_end: str,
) -> pd.DataFrame:
    """Admit one bounded original ZIP, exact metadata/grid and vintage labels."""
    raw = Path(path).read_bytes()
    if len(raw) > 8 * 1024**2:
        raise ValueError("EPU archive compressed size")
    if expected_vintages != sorted(set(expected_vintages)) or not expected_vintages:
        raise ValueError("Unique increasing requested vintages required")
    for label in expected_vintages:
        if str(date.fromisoformat(label)) != label:
            raise ValueError("Canonical vintage dates required")
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) != 2 or len({i.filename for i in infos}) != 2:
            raise ValueError("One README and one vintage CSV required")
        if any(i.flag_bits & 1 or "/" in i.filename or "\\" in i.filename or i.file_size > 12 * 1024**2 for i in infos):
            raise ValueError("Unsupported or oversized archive member")
        if sum(i.file_size for i in infos) > 16 * 1024**2:
            raise ValueError("EPU archive expanded size")
        names = {i.filename for i in infos}
        csv_name = f"vintages_starting_{expected_vintages[0]}.csv"
        if names != {"README.txt", csv_name}:
            raise ValueError("Unexpected EPU archive names")
        readme = archive.read("README.txt").decode("utf-8-sig")
        data = archive.read(csv_name).decode("utf-8-sig")
    if re.findall(r"(?m)^Series ID:\s*(\S+)\s*$", readme) != ["USEPUINDXD"]:
        raise ValueError("US daily EPU series mismatch")
    if "Output Format: Observations by Vintage Date, All Observations" not in readme:
        raise ValueError("Complete vintage output required")
    for key, value in [("Units", "Index"), ("Frequency", "Daily, 7-Day"), ("Seasonal Adjustment", "Not Seasonally Adjusted")]:
        if not re.search(rf"(?m)^{re.escape(key)}\s*\n{re.escape(value)}\s+\d{{4}}-\d{{2}}-\d{{2}}\s+Current\s*$", readme):
            raise ValueError(f"EPU metadata mismatch: {key}")
    sections = readme.split("Vintage Dates Specified:")
    if len(sections) != 2 or re.findall(r"(?m)^\d{4}-\d{2}-\d{2}$", sections[1]) != expected_vintages:
        raise ValueError("README requested vintage mismatch")
    frame = pd.read_csv(StringIO(data), dtype=str, keep_default_na=False)
    columns = ["observation_date"] + [f"USEPUINDXD_{v.replace('-', '')}" for v in expected_vintages]
    if list(frame.columns) != columns:
        raise ValueError("Exact requested vintage columns required")
    # ALFRED omits the trailing calendar dates for which EVERY selected vintage
    # is unavailable. Preserve the observed tail; never fill it to the request.
    if frame.empty or frame.observation_date.iloc[0] != observation_start:
        raise ValueError("Requested observation start required")
    tail = pd.Timestamp(frame.observation_date.iloc[-1])
    if tail > pd.Timestamp(observation_end):
        raise ValueError("Observation beyond requested range")
    dates = pd.date_range(observation_start, tail, freq="D")
    if list(frame.observation_date) != list(dates.strftime("%Y-%m-%d")):
        raise ValueError("Complete unique ordered daily observation grid required")
    result = pd.DataFrame(index=dates)
    for vintage, column in zip(expected_vintages, columns[1:], strict=True):
        text = frame[column]
        missing = text.isin(["", "."])
        bad = ~missing & ~text.str.fullmatch(r"\d+(?:\.\d+)?")
        if bad.any():
            raise ValueError("Invalid EPU point; no coercion or clipping")
        numeric = pd.to_numeric(text.mask(missing), errors="raise").to_numpy(dtype=float)
        if not np.isfinite(numeric[~missing.to_numpy()]).all():
            raise ValueError("Nonfinite EPU point")
        if np.isfinite(numeric[dates > pd.Timestamp(vintage)]).any():
            raise ValueError("Future observation in historical vintage")
        result[vintage] = numeric
    return result


def epu_uncertainty_states(snapshots: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Frozen 30-day versus preceding365-day means ending decisiondate-minus7.

    All395 calendar observations are required. Zero is an observed value;
    empty/invalid cells and missing exact vintages remain unknown.
    """
    if not isinstance(snapshots.index, pd.DatetimeIndex) or snapshots.index.tz is not None:
        raise ValueError("Naive daily observation index required")
    if snapshots.index.has_duplicates or not snapshots.index.is_monotonic_increasing:
        raise ValueError("Unique ordered daily observations required")
    if snapshots.columns.has_duplicates or decisions.decision.duplicated().any():
        raise ValueError("Duplicate vintage or decision")
    rows = []
    for item in decisions.itertuples(index=False):
        day = date.fromisoformat(item.decision)
        cutoff = pd.Timestamp(item.decision_at)
        if cutoff.tz is None or cutoff.tz_convert("America/New_York").date() != day:
            raise ValueError("Exact timezone-aware original decision required")
        vintage = day - timedelta(days=1)
        available = datetime.combine(vintage + timedelta(days=1), time(1), ZoneInfo("America/Chicago"))
        end = pd.Timestamp(day - timedelta(days=7))
        start = end - pd.Timedelta(days=394)
        record = dict(decision=item.decision, decision_at=cutoff.isoformat(), vintage_date=str(vintage),
                      available_at=pd.Timestamp(available).tz_convert("UTC").isoformat(),
                      source_window_start=start.strftime("%Y-%m-%d"), source_window_end=end.strftime("%Y-%m-%d"),
                      state_known=False, uncertainty_high=None, recent_mean=np.nan, preceding_mean=np.nan,
                      recent_count=0, preceding_count=0, status="unknown_exact_vintage_or_window")
        if pd.Timestamp(available) >= cutoff:
            record["status"] = "unknown_vintage_not_yet_available"
        elif str(vintage) in snapshots:
            grid = pd.date_range(start, end, freq="D")
            values = snapshots[str(vintage)].reindex(grid).to_numpy(dtype=float)
            recent, history = values[-30:], values[:-30]
            record.update(recent_count=int(np.isfinite(recent).sum()), preceding_count=int(np.isfinite(history).sum()))
            if np.isfinite(values).all() and (values >= 0).all():
                recent_mean = float(recent.mean())
                history_mean = float(history.mean())
                if history_mean > 0:
                    record.update(state_known=True, uncertainty_high=recent_mean > history_mean,
                                  recent_mean=recent_mean, preceding_mean=history_mean, status="known")
                else:
                    record["status"] = "unknown_nonpositive_historical_mean"
        rows.append(record)
    return pd.DataFrame(rows)
