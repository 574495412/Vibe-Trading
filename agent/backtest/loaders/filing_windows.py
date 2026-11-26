"""Local time-only admission of disclosure reaction endpoints.

Does not read prices, compute factors, rank securities or simulate an account.
Availability lag is an explicit research assumption, not a certified feed delay.
"""
from __future__ import annotations

from typing import Any

import pandas as pd


def admitted_filing_windows(records: list[dict[str, Any]], *, session_closes: pd.Series,
                            decision_clocks: pd.Series, reaction_closes: int = 4,
                            lag: pd.Timedelta = pd.Timedelta(hours=1),
                            max_age: pd.Timedelta = pd.Timedelta(days=90)) -> dict:
    """Choose latest known event with N completed post-availability closes.

    Endpoints span N observed exchange closes (N-1 close-to-close returns),
    using strictly post-availability endpoints. This differs from the legacy US
    preparation helper, which uses four closes surrounding availability (normally
    two before and two after); equality in interval count does not make these
    the same signal. A new event with
    an unfinished reaction window does not yet replace the previous completed
    event. Equal-clock announcements remain distinct in ``windows``; deterministic
    tie-breaking uses numeric publication ID, with no semantic merging.
    Price completeness and corporate-action segments require separate admission.
    """
    if (type(reaction_closes) is not int or reaction_closes < 2 or pd.isna(lag) or pd.isna(max_age)
            or lag < pd.Timedelta(0) or max_age <= pd.Timedelta(0)):
        raise ValueError('Invalid reaction window, availability lag or event age')
    def clocked(series, name):
        if (not isinstance(series.index, pd.DatetimeIndex) or series.index.hasnans
                or not series.index.is_unique or not series.index.is_monotonic_increasing):
            raise ValueError(name + ' labels must be unique and chronological')
        for stamp in series:
            if pd.isna(stamp) or pd.Timestamp(stamp).tzinfo is None:
                raise ValueError(name + ' clocks must be known and timezone-aware')
        values = pd.DatetimeIndex(pd.to_datetime(series, utc=True))
        if not values.is_unique or not values.is_monotonic_increasing:
            raise ValueError(name + ' clocks must be unique and chronological')
        return values
    closes, decisions = clocked(session_closes, 'session'), clocked(decision_clocks, 'decision')
    if len(closes) < reaction_closes:
        raise ValueError('Insufficient supplied exchange closes')
    windows, skipped, seen = [], [], set()
    for row in records:
        identity = (row['stock_code'], row['news_id'], row['language'])
        if identity in seen or not str(row['news_id']).isdigit():
            raise ValueError('Duplicate/invalid publication identity')
        seen.add(identity)
        release = pd.Timestamp(row['release_utc'])
        if pd.isna(release) or release.tzinfo is None:
            raise ValueError('Known timezone-aware publication clock required')
        known = release.tz_convert('UTC') + lag
        first = int(closes.searchsorted(known, side='left'))
        last = first + reaction_closes - 1
        if last >= len(closes):
            skipped.append({'identity': identity, 'reason': 'reaction_window_not_complete_in_calendar'})
            continue
        windows.append({'stock_code': row['stock_code'], 'news_id': row['news_id'], 'language': row['language'],
                        'release_utc': release.isoformat(), 'available_at': known.isoformat(),
                        'sessions': [str(pd.Timestamp(x).date()) for x in session_closes.index[first:last + 1]],
                        'window_close_utc': closes[last].isoformat(),
                        'historical_vintage_certified': row.get('historical_vintage_certified', False),
                        'historical_revision_clock': row.get('historical_revision_clock')})
    chosen = []
    for label, cutoff in zip(decision_clocks.index, decisions, strict=True):
        by_stock = {}
        for window in windows:
            known, ended = pd.Timestamp(window['available_at']), pd.Timestamp(window['window_close_utc'])
            if cutoff - max_age <= known <= ended <= cutoff:
                previous = by_stock.get(window['stock_code'])
                if previous is None or (known, int(window['news_id'])) > (pd.Timestamp(previous['available_at']), int(previous['news_id'])):
                    by_stock[window['stock_code']] = window
        chosen.extend({'decision': str(pd.Timestamp(label).date()), 'decision_utc': cutoff.isoformat(), **w}
                      for w in by_stock.values())
    return {'windows': windows, 'chosen': chosen, 'skipped': skipped,
            'endpoint_convention': f'{reaction_closes} closes, {reaction_closes - 1} close-to-close returns',
            'price_contract_checked': False, 'historical_vintage_certified': False}
