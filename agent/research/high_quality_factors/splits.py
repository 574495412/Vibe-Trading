"""Offline helper for purging forward-return labels at a time cutoff.

Rows represent the complete, ordered price-bar calendar used to construct
``price[t + horizon] / price[t] - 1``. This helper only partitions timestamps;
it does not fetch data, compute returns, check data availability, select a
factor, correct multiple testing, or establish investable performance.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PurgedSplit:
    """Boolean masks indexed by the supplied calendar, with disjoint roles.

    ``train`` labels finish at or before the cutoff. ``test`` signals start
    strictly after the cutoff and have a timestamp for their endpoint.
    ``purged`` signals occur by the cutoff but end after it. ``incomplete``
    signals have no endpoint in the supplied calendar. A timestamp for an
    endpoint does not imply that a particular instrument has a valid price.
    """

    train: pd.Series
    test: pd.Series
    purged: pd.Series
    incomplete: pd.Series


def purged_forward_split(
    calendar: pd.DatetimeIndex, horizon: int, cutoff: str | pd.Timestamp
) -> PurgedSplit:
    """Split a bar calendar, excluding training labels crossing ``cutoff``.

    The cutoff may lie between bars, but must fall from the first bar up to
    (and excluding) the last. All timestamps and the cutoff must either be
    timezone-naive or timezone-aware; aware cutoffs are converted to the
    calendar timezone. Horizon counts rows in this calendar, not calendar days.
    """
    if not isinstance(calendar, pd.DatetimeIndex):
        raise ValueError("calendar must be a DatetimeIndex")
    if calendar.hasnans or not calendar.is_unique or not calendar.is_monotonic_increasing:
        raise ValueError("calendar must be sorted, unique, and contain no NaT")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if len(calendar) <= horizon:
        raise ValueError("calendar must contain more rows than horizon")
    if not isinstance(cutoff, (str, pd.Timestamp)):
        raise ValueError("cutoff must be a timestamp or date string")
    try:
        boundary = pd.Timestamp(cutoff)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("cutoff must be a valid timestamp") from exc
    if pd.isna(boundary):
        raise ValueError("cutoff must be a valid timestamp")
    if (calendar.tz is None) != (boundary.tz is None):
        raise ValueError("cutoff and calendar must agree on timezone awareness")
    if calendar.tz is not None:
        boundary = boundary.tz_convert(calendar.tz)
    if not calendar[0] <= boundary < calendar[-1]:
        raise ValueError("cutoff must lie within the calendar before its last bar")

    positions = np.arange(len(calendar))
    complete = positions + horizon < len(calendar)
    endpoint = pd.Series(calendar, index=calendar).shift(-horizon)
    prior = calendar <= boundary
    ends_by_cutoff = (endpoint <= boundary).to_numpy()
    masks = {
        "train": complete & prior & ends_by_cutoff,
        "test": complete & ~prior,
        "purged": complete & prior & ~ends_by_cutoff,
        "incomplete": ~complete,
    }
    return PurgedSplit(**{name: pd.Series(mask, index=calendar) for name, mask in masks.items()})
