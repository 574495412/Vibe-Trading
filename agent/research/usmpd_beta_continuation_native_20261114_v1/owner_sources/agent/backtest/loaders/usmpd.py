"""Pinned SF Fed policy-communication inputs, without PCA or trading scores.

Actual capture availability is the default. Retrospective event-window clocks
require an explicit counterfactual query; they do not certify historical feeds.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from numbers import Real
import hashlib
import re
import zipfile
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

KINDS = ('Statements', 'Press Conferences', 'Monetary Events', 'Minutes')
RATES = ('MP1', 'MP2', *(f'FF{i}' for i in range(1, 7)),
         *(f'ED{i}' for i in range(1, 9)), 'OIS1Y', 'OIS2Y', 'UST3M', 'UST6M',
         'UST2Y', 'UST5Y', 'UST10Y', 'UST30Y', 'TIPS5Y', 'TIPS10Y', 'TIPS30Y')
RETURNS = ('SP500', 'SPFUT', 'DXY', 'EURUSD', 'USDJPY')
SOURCE = 'https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/'


def _contains_formula(xml):
    return next(ET.fromstring(xml).iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f'), None) is not None


def _instant(value, label):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError(label + ' requires a timezone-aware instant')
    return stamp.tz_convert('UTC')


def normalize_usmpd_sheets(sheets, *, source_sha256, captured_at, processing_minutes=60):
    """Validate raw workbook frames and preserve each missing instrument value.

    `date_time` is Eastern local time. Monetary Events end at the matched press
    conference's timestamp+60min, or statement+20min without a press conference.
    Overlapping statement/PC/combined windows share a communication group ID;
    they must not be counted as three independent policy shocks.
    """
    if (not isinstance(source_sha256, str) or not re.fullmatch('[a-f0-9]{64}', source_sha256)
            or set(sheets) != set(KINDS)):
        raise ValueError('Exact source hash and four event sheets required')
    captured = _instant(captured_at, 'captured_at')
    if (isinstance(processing_minutes, bool) or not isinstance(processing_minutes, int)
            or not 0 <= processing_minutes <= 1440):
        raise ValueError('Explicit bounded processing delay required')
    prepared = {}
    for kind in KINDS:
        flags = ['SEP', 'Unscheduled'] if kind in ('Statements', 'Monetary Events') else []
        if kind == 'Monetary Events': flags += ['PC']
        expected = ['Date', 'date_time', *flags, *RATES, *RETURNS]
        frame = sheets[kind].copy()
        if list(frame.columns) != expected or frame.empty:
            raise ValueError('Exact ordered USMPD schema required: ' + kind)
        for field in ['Date', 'date_time']:
            # Excel serials/strings must not be silently interpreted as dates.
            if not pd.api.types.is_datetime64_dtype(frame[field]):
                raise ValueError('Typed naive original workbook dates required')
        if (frame.Date.dt.normalize().ne(frame.Date).any()
                or frame.Date.ne(frame.date_time.dt.normalize()).any()
                or frame.Date.duplicated().any() or frame.date_time.isna().any()
                or not frame.date_time.is_monotonic_increasing):
            raise ValueError('Consistent unique ordered event dates required')
        for field in flags:
            if not frame[field].map(lambda v: isinstance(v, Real) and not isinstance(v, (bool, np.bool_)) and np.isfinite(v) and v in (0, 1)).all():
                raise ValueError('Explicit 0/1 source flags required')
        frame['event_at'] = frame.date_time.dt.tz_localize('America/New_York', ambiguous='raise', nonexistent='raise').dt.tz_convert('UTC')
        prepared[kind] = frame
    statements, combined = prepared['Statements'], prepared['Monetary Events']
    press = prepared['Press Conferences'].set_index('Date')
    if (list(statements.Date) != list(combined.Date)
            or not statements[['Date','date_time','SEP','Unscheduled']].equals(combined[['Date','date_time','SEP','Unscheduled']])
            or set(press.index) != set(combined.loc[combined.PC.eq(1), 'Date'])):
        raise ValueError('Statement/press/combined event identities disagree')
    rows = []
    for kind, frame in prepared.items():
        for item in frame.itertuples(index=False):
            event = item.event_at
            start = event - pd.Timedelta(minutes=10)
            end = event + pd.Timedelta(minutes=60 if kind == 'Press Conferences' else 20)
            if kind == 'Monetary Events' and item.PC:
                pc = press.loc[item.Date, 'event_at']
                if pc <= event: raise ValueError('Press conference must follow statement')
                end = pc + pd.Timedelta(minutes=60)
            modeled = end + pd.Timedelta(minutes=processing_minutes)
            if end > captured:
                raise ValueError('Captured file contains an unfinished event window')
            event_id = kind + ':' + event.isoformat()
            group = ('MINUTES:' if kind == 'Minutes' else 'FOMC:') + str(item.Date.date())
            for field in (*RATES, *RETURNS):
                value = getattr(item, field)
                missing = value is None or (isinstance(value, Real) and not isinstance(value, (bool, np.bool_)) and np.isnan(value))
                if not missing and (not isinstance(value, Real) or isinstance(value, (bool, np.bool_)) or not np.isfinite(value)):
                    raise ValueError('Numeric finite or truly missing instrument values required')
                rows.append(dict(event_id=event_id, communication_group_id=group, event_kind=kind,
                    event_at=event, window_start_at=start, window_end_at=end,
                    modeled_available_at=modeled, captured_available_at=max(captured, modeled),
                    instrument=field, unit='percentage_points' if field in RATES else 'percent_return',
                    value=np.nan if missing else float(value), value_known=not missing,
                    status='unknown_source_value' if missing else 'observed_in_captured_vintage',
                    source_url=SOURCE, content_sha256=source_sha256,
                    historical_first_seen_certified=False))
    result = pd.DataFrame(rows)
    return result.sort_values(['event_at', 'event_kind', 'instrument']).reset_index(drop=True)


def load_usmpd_workbook(path, *, expected_sha256, captured_at, processing_minutes=60):
    """Read exact bounded XLSX bytes; formulas and unverified headers reject."""
    raw = Path(path).read_bytes()
    if (not 1000 <= len(raw) <= 5*1024**2 or not isinstance(expected_sha256, str)
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('Bounded pinned USMPD source bytes required')
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        if (sum(i.file_size for i in archive.infolist()) > 20*1024**2
                or len(archive.namelist()) != len(set(archive.namelist()))):
            raise ValueError('Bounded unique workbook members required')
        for name in archive.namelist():
            if name.startswith('xl/worksheets/') and name.endswith('.xml') and _contains_formula(archive.read(name)):
                raise ValueError('Source formulas cannot substitute observed values')
    sheets = pd.read_excel(BytesIO(raw), sheet_name=None, engine='openpyxl')
    if set(sheets) != {'README', *KINDS}:
        raise ValueError('Exact original USMPD worksheet identities required')
    # Read README without treating its second row as an implicit table header.
    notes = pd.read_excel(BytesIO(raw), sheet_name='README', header=None, engine='openpyxl')
    text = '\n'.join(str(v) for v in notes.to_numpy().ravel() if pd.notna(v))
    for wording in ['United States Monetary Policy Event-Study Database (USMPD)',
                    '30-minute window from 10 minutes before to 20 minutes after',
                    '70-minute window from 10 minutes before to 60 minutes after',
                    'Changes in interest rates (MP1 to TIPS30Y) are in percentage points',
                    'Returns for stock market and dollar (SP500 to USDJPY) are in percent']:
        if wording not in text: raise ValueError('Source method/units changed')
    return normalize_usmpd_sheets({k:sheets[k] for k in KINDS}, source_sha256=expected_sha256,
        captured_at=captured_at, processing_minutes=processing_minutes)


def usmpd_observations_at(observations, *, as_of, counterfactual_event_clock=False):
    """Select raw completed-window observations; no imputation or fitted factor.

    Default availability is actual capture, never a retroactive historical
    publisher feed. The opt-in counterfactual uses window_end + declared delay
    and remains explicitly marked. No-row output is not a zero-news assertion.
    """
    cutoff = _instant(as_of, 'as_of')
    if not isinstance(counterfactual_event_clock, bool):
        raise ValueError('Explicit boolean counterfactual switch required')
    clock = 'modeled_available_at' if counterfactual_event_clock else 'captured_available_at'
    result = observations.loc[observations[clock].le(cutoff)].copy()
    result['available_at'] = result[clock]
    result['counterfactual_event_clock'] = counterfactual_event_clock
    return result.reset_index(drop=True)
