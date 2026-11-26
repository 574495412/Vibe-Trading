"""Price-only month-reference stop observations; no simulated account or fills."""
import math

import exchange_calendars as xcals
import pandas as pd


def monthly_stop_reference(symbol, frame, timestamp, events):
    """Exact prior-XNYS-month close in current split units, using past rows only.

    Cash dividends are deliberately excluded. Surviving/incoming non-split
    actions cannot be treated as equivalent relative-price references.
    """
    day = pd.Timestamp(timestamp).tz_localize(None).normalize()
    calendar = xcals.get_calendar('XNYS')
    if not calendar.is_session(day):
        raise ValueError('Monthly stop requires an actual XNYS observation')
    first = calendar.date_to_session(day.replace(day=1), direction='next')
    anchor = calendar.previous_session(first).tz_localize(None)
    if not isinstance(frame.index, pd.DatetimeIndex) or not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('Unique chronological native price bars required')
    if anchor not in frame.index:
        raise ValueError(f'UNKNOWN_MONTHLY_STOP_REFERENCE:{symbol}:{anchor.date()}')
    raw = float(frame.at[anchor, 'close'])
    if not math.isfinite(raw) or raw <= 0:
        raise ValueError(f'UNKNOWN_MONTHLY_STOP_REFERENCE:{symbol}:{anchor.date()}')
    ratio = 1.
    for event in events:
        action_day = pd.Timestamp(event['date']).tz_localize(None).normalize()
        if not anchor < action_day <= day or event['kind'] in {'dividend', 'cash_dividend'}:
            continue
        if event['symbol'] != symbol and event.get('child') != symbol:
            continue
        if event['symbol'] != symbol or event['kind'] != 'split':
            raise ValueError(f"UNKNOWN_MONTHLY_STOP_ACTION:{symbol}:{event['date']}:{event['kind']}")
        value = float(event['ratio'])
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Positive finite native split ratio required')
        ratio *= value
    reference = raw / ratio
    if not math.isfinite(reference) or reference <= 0:
        raise ValueError('Positive finite transformed month reference required')
    return dict(month=day.strftime('%Y-%m'), anchor=str(anchor.date()),
                raw_reference_close=raw, split_ratio=ratio, reference_close=reference,
                stop_level=reference * .9)
