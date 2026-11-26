"""Local admission of exact ALFRED SAHMREALTIME monthly vintage snapshots.

This consumes the published diagnostic. It does not recompute U3, certify
feed delivery, or replace it with SAHMCURRENT or today's revised history.
"""
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path
import re
from zoneinfo import ZoneInfo
import zipfile

import numpy as np
import pandas as pd
import exchange_calendars as xcals


def load_sahm_vintage_archive(path, *, expected_vintages, observation_start, observation_end):
    """Validate the bounded original ZIP, metadata and exact monthly grid."""
    if not expected_vintages or expected_vintages != sorted(set(expected_vintages)):
        raise ValueError('Unique increasing requested vintage dates required')
    for value in expected_vintages + [observation_start, observation_end]:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError('Canonical dates required')
    start, end = pd.Timestamp(observation_start), pd.Timestamp(observation_end)
    if start.day != 1 or end < start:
        raise ValueError('Ordered monthly observation range starting on month first required')
    raw = Path(path).read_bytes()
    if len(raw) > 8 * 2**20:
        raise ValueError('Oversized Sahm archive')
    name = f'vintages_starting_{expected_vintages[0]}.csv'
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) != 2 or {i.filename for i in infos} != {'README.txt', name}:
            raise ValueError('One original README and exact vintage CSV required')
        if any(i.flag_bits & 1 or i.file_size > 12 * 2**20 for i in infos):
            raise ValueError('Unsupported or oversized archive member')
        if sum(i.file_size for i in infos) > 16 * 2**20:
            raise ValueError('Oversized expanded Sahm archive')
        readme = archive.read('README.txt').decode('utf-8-sig')
        text = archive.read(name).decode('utf-8-sig')
    if re.findall(r'(?m)^Series ID:\s*(\S+)\s*$', readme) != ['SAHMREALTIME']:
        raise ValueError('Exact real-time Sahm series required')
    if 'Output Format: Observations by Vintage Date, All Observations' not in readme:
        raise ValueError('All observations by vintage required')
    for key, value in [('Units', 'Percentage Points'), ('Frequency', 'Monthly'),
                       ('Seasonal Adjustment', 'Seasonally Adjusted')]:
        if not re.search(rf'(?m)^{re.escape(key)}\s*\n{re.escape(value)}\s+\d{{4}}-\d{{2}}-\d{{2}}\s+Current\s*$', readme):
            raise ValueError(f'Sahm metadata mismatch: {key}')
    sections = readme.split('Vintage Dates Specified:')
    if len(sections) != 2 or re.findall(r'(?m)^\d{4}-\d{2}-\d{2}$', sections[1]) != expected_vintages:
        raise ValueError('Exact README vintage dates required')
    frame = pd.read_csv(StringIO(text), dtype=str, keep_default_na=False)
    columns = ['observation_date'] + [f'SAHMREALTIME_{v.replace("-", "")}' for v in expected_vintages]
    if frame.empty or list(frame.columns) != columns:
        raise ValueError('Exact unique vintage columns required')
    if frame.observation_date.iloc[0] != observation_start:
        raise ValueError('Exact observation start required')
    tail = pd.Timestamp(frame.observation_date.iloc[-1])
    if tail > end or tail.day != 1:
        raise ValueError('Requested monthly observation boundary required')
    dates = pd.date_range(start, tail, freq='MS')
    if list(frame.observation_date) != list(dates.strftime('%Y-%m-%d')):
        raise ValueError('Complete ordered monthly observation grid required')
    result = pd.DataFrame(index=dates)
    for vintage, column in zip(expected_vintages, columns[1:], strict=True):
        values = frame[column]
        missing = values.isin(['', '.'])
        if (~missing & ~values.str.fullmatch(r'-?\d+(?:\.\d+)?')).any():
            raise ValueError('Invalid Sahm point; no coercion or clipping')
        numeric = pd.to_numeric(values.mask(missing), errors='raise').to_numpy(dtype=float)
        if not np.isfinite(numeric[~missing.to_numpy()]).all():
            raise ValueError('Nonfinite Sahm point')
        if np.isfinite(numeric[dates > pd.Timestamp(vintage)]).any():
            raise ValueError('Future observation in historical Sahm vintage')
        result[vintage] = numeric
    return result


def monthly_sahm_states(snapshots, decisions):
    """Published >=0.50pp alarm at exact month-end/vintage; unknown never zero.

    The input uses observation months, not release dates. Only the expected
    previous calendar month from the exact day-minus-one vintage is selected.
    Snapshot availability is modeled at next-day01:00America/Chicago.
    """
    if (not isinstance(snapshots, pd.DataFrame) or snapshots.empty
            or not isinstance(snapshots.index, pd.DatetimeIndex) or snapshots.index.tz is not None
            or not snapshots.index.is_unique or not snapshots.index.is_monotonic_increasing
            or not snapshots.index.is_month_start.all() or not snapshots.columns.is_unique):
        raise ValueError('Unique ordered monthly snapshots required')
    for vintage in snapshots.columns:
        if not isinstance(vintage, str) or date.fromisoformat(vintage).isoformat() != vintage:
            raise ValueError('Canonical vintage labels required')
    if not isinstance(decisions, pd.DatetimeIndex) or decisions.empty or decisions.tz is not None:
        raise ValueError('Naive observed XNYS decision dates required')
    if not decisions.is_unique or not decisions.is_monotonic_increasing:
        raise ValueError('Unique ordered decisions required')
    calendar = xcals.get_calendar('XNYS', start=decisions[0]-pd.Timedelta(days=40),
                                 end=decisions[-1]+pd.Timedelta(days=40))
    rows = []
    for day in decisions:
        month_sessions = calendar.sessions_in_range(day.to_period('M').start_time, day.to_period('M').end_time.normalize())
        if day != month_sessions[-1]:
            raise ValueError('Actual XNYS month-end close required')
        cutoff = pd.Timestamp(calendar.schedule.loc[day, 'close'])
        vintage = day.date() - timedelta(days=1)
        available = pd.Timestamp(datetime.combine(vintage+timedelta(days=1), time(1), ZoneInfo('America/Chicago')))
        reference = (day.to_period('M')-1).start_time
        record = dict(decision=str(day.date()), decision_at=cutoff.isoformat(),
            vintage_date=str(vintage), available_at=available.tz_convert('UTC').isoformat(),
            reference_period=str(reference.to_period('M')), state_known=False,
            sahm_value=np.nan, risk_high=None, status='unknown_exact_vintage_or_reference')
        if available >= cutoff:
            record['status'] = 'unknown_vintage_not_yet_available'
        elif str(vintage) in snapshots and reference in snapshots.index:
            value = snapshots.loc[reference, str(vintage)]
            if isinstance(value, (bool, np.bool_)):
                raise ValueError('Boolean is not a Sahm observation')
            if pd.notna(value):
                value = float(value)
                if not np.isfinite(value):
                    raise ValueError('Nonfinite Sahm observation')
                record.update(state_known=True, sahm_value=value, risk_high=value >= 0.50, status='known')
        rows.append(record)
    return pd.DataFrame(rows).astype({'risk_high': 'boolean'})
