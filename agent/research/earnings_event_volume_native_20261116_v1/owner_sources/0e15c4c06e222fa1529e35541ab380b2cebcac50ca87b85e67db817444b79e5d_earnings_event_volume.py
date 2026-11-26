"""Local native admission of volume around original SEC earnings-category events.

Owns only completed daily-volume inputs, not event selection, prediction scores
or funded account returns. See earnings_event_volume.md for source differences.
"""
from __future__ import annotations

import math
import re

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def earnings_event_volume_inputs(volume: pd.DataFrame, selected_events: dict,
                                 decision_clocks: pd.Series, unit_events: list[dict]) -> dict:
    """Admit source [-1,+1]/[-63,-8] means for an already selected SEC event.

    The event anchor is the SEC acceptance's New York date (next XNYS session
    for a non-session date), not a certified initial earnings-release date.
    Selection is supplied by the existing frozen event manifest. No older event
    substitutes for missing data. Every needed share-volume observation must be
    finite/nonnegative; no compressed missing sessions or monthly aggregation.
    """
    if (not isinstance(volume, pd.DataFrame) or volume.empty
            or not isinstance(volume.index, pd.DatetimeIndex) or volume.index.tz is not None
            or volume.index.hasnans or not volume.index.is_unique
            or not volume.index.is_monotonic_increasing or not volume.columns.is_unique):
        raise ValueError('Unique ordered naive daily-volume session labels required')
    cal = xcals.get_calendar('XNYS', start=volume.index[0]-pd.Timedelta(days=10),
                            end=volume.index[-1]+pd.Timedelta(days=10))
    if not volume.index.equals(cal.sessions_in_range(volume.index[0], volume.index[-1])):
        raise ValueError('Complete XNYS session grid required; gaps cannot be compressed')
    if (not isinstance(decision_clocks, pd.Series)
            or not isinstance(decision_clocks.index, pd.DatetimeIndex)
            or decision_clocks.index.tz is not None or decision_clocks.index.hasnans
            or not decision_clocks.index.is_unique or not decision_clocks.index.is_monotonic_increasing
            or not decision_clocks.index.isin(volume.index).all()):
        raise ValueError('Observed ordered decision session labels required')
    clocks = {}
    for day, value in decision_clocks.items():
        stamp = pd.Timestamp(value)
        if pd.isna(stamp) or stamp.tzinfo is None or stamp < cal.session_close(day):
            raise ValueError('Aware post-close decision clocks required')
        if stamp.tz_convert('America/New_York').date() != day.date():
            raise ValueError('Decision clock must be on its labeled exchange date')
        clocks[day.strftime('%Y-%m-%d')] = stamp.tz_convert('UTC')
    by_symbol = {}
    for row in unit_events:
        day = pd.Timestamp(row['date'])
        if pd.isna(day) or day.tzinfo is not None or day != day.normalize():
            raise ValueError('Explicit dated unit-event exclusions required')
        by_symbol.setdefault(row['symbol'], []).append(day)
    if set(selected_events) - set(volume.columns):
        raise ValueError('Selected event symbols must match volume columns')
    index = decision_clocks.index
    event_mean = pd.DataFrame(np.nan, index=index, columns=volume.columns)
    reference_mean = event_mean.copy()
    selected = {}
    for symbol, rows in selected_events.items():
        for row in rows:
            day = row['decision']
            if day not in clocks:
                continue
            key = (day, symbol)
            if key in selected:
                raise ValueError('One original selected event per stock and decision required')
            selected[key] = row
    ledger = []
    for day, cutoff in clocks.items():
        label = pd.Timestamp(day)
        for symbol in volume.columns:
            row = selected.get((day, symbol))
            proof = dict(decision=day, symbol=symbol, decision_utc=cutoff.isoformat(),
                         status='unknown', reason='no_original_selected_event',
                         event_mean=None, reference_mean=None,
                         initial_earnings_release_certified=False,
                         historical_first_seen_certified=False)
            if row is None:
                ledger.append(proof)
                continue
            known = pd.Timestamp(row['known_at'])
            completed = pd.Timestamp(row['window_close_utc'])
            if (pd.isna(known) or known.tzinfo is None or pd.isna(completed)
                    or completed.tzinfo is None
                    or not re.fullmatch(r'\d{10}-\d{2}-\d{6}', str(row['accession']))
                    or not re.fullmatch(r'\d{10}', str(row['issuer_cik']))):
                raise ValueError('Original accession, issuer and aware event clocks required')
            acceptance = known-pd.Timedelta(hours=1)
            # Legacy report_date is the reported event date, not filingDate.
            # It can legitimately precede acceptance; never infer release time
            # from this date-only field. Anchor solely to the known SEC clock.
            anchor_date = acceptance.tz_convert('America/New_York').tz_localize(None).normalize()
            proof.update(accession=row['accession'], issuer_cik=row['issuer_cik'],
                         sec_date=str(anchor_date.date()), legacy_event_report_date=row.get('report_date'),
                         known_at=known.isoformat(),
                         original_window_close_utc=completed.isoformat())
            if known > cutoff or completed > cutoff:
                proof['reason'] = 'original_event_not_yet_admissible'
                ledger.append(proof)
                continue
            anchor = int(volume.index.searchsorted(anchor_date, side='left'))
            if anchor >= len(volume.index) or anchor < 63 or anchor+1 >= len(volume.index):
                proof['reason'] = 'insufficient_complete_session_history'
                ledger.append(proof)
                continue
            end_close = cal.session_close(volume.index[anchor+1])
            proof.update(anchor=str(volume.index[anchor].date()),
                         reference_sessions=[str(d.date()) for d in volume.index[anchor-63:anchor-7]],
                         event_sessions=[str(d.date()) for d in volume.index[anchor-1:anchor+2]],
                         event_window_close_utc=end_close.isoformat())
            if end_close > cutoff:
                proof['reason'] = 'event_volume_not_completed'
            elif any(volume.index[anchor-63] <= d <= volume.index[anchor+1]
                     for d in by_symbol.get(symbol, [])):
                proof['reason'] = 'crossed_known_unit_event'
            else:
                reference = volume[symbol].iloc[anchor-63:anchor-7].to_numpy(dtype=float)
                event = volume[symbol].iloc[anchor-1:anchor+2].to_numpy(dtype=float)
                assert len(reference) == 56 and len(event) == 3
                if (not np.isfinite(reference).all() or not np.isfinite(event).all()
                        or (reference < 0).any() or (event < 0).any()):
                    proof['reason'] = 'missing_or_invalid_daily_volume'
                else:
                    # fsum fixes summation independently of frame block/stride layout.
                    ref = math.fsum(map(float, reference))/56
                    evt = math.fsum(map(float, event))/3
                    if ref <= 0 or not math.isfinite(evt/ref):
                        proof['reason'] = 'zero_reference_or_nonfinite_ratio'
                    else:
                        reference_mean.at[label, symbol] = ref
                        event_mean.at[label, symbol] = evt
                        proof.update(status='known', reason=None, event_mean=evt, reference_mean=ref)
            ledger.append(proof)
    return dict(panel=dict(event_share_volume_mean=event_mean,
                           reference_share_volume_mean=reference_mean), ledger=ledger,
                source_offsets=dict(event=[-1, 1], reference=[-63, -8]),
                reference_sessions=56, event_sessions=3,
                source_earnings_date_replication=False,
                selection='Supplied original SEC2.02 event selection, never reselected here')
