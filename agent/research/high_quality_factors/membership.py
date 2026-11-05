"""Translate point-in-time membership records into a fail-closed signal mask.

This validates timestamps supplied by a data source; it cannot prove that the
source's timestamps, universe, security identities or vintages are correct.
Unknown records are excluded without being silently relabelled nonmembers.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MembershipView:
    eligible: pd.DataFrame
    reason: pd.DataFrame


def membership_at_close(
    membership: pd.DataFrame, known_at: pd.DataFrame
) -> MembershipView:
    """Apply each record only if known no later than its session close.

    Both input frames must have an identical, complete session-close calendar
    (timezone-aware DatetimeIndex) and permanent-ID columns. Membership values
    are True, False or missing; each nonmissing value needs a timezone-aware
    timestamp in ``known_at``. Missing records, missing timestamps and records
    first known after close all become ineligible, with distinct reasons.
    Alignment and timestamps are checked, not the truth or completeness of
    the underlying history. Prices and execution eligibility are separate.
    """
    if not isinstance(membership, pd.DataFrame) or not isinstance(known_at, pd.DataFrame):
        raise ValueError("membership and known_at must be DataFrames")
    idx = membership.index
    if (not isinstance(idx, pd.DatetimeIndex) or len(idx) == 0 or idx.tz is None or idx.hasnans
            or not idx.is_unique or not idx.is_monotonic_increasing):
        raise ValueError("index must be a sorted unique timezone-aware close calendar")
    if len(set(idx.tz_convert("America/New_York").date)) != len(idx):
        raise ValueError("calendar must contain at most one close per New York session date")
    if (not membership.columns.is_unique or membership.columns.hasnans
            or len(membership.columns) == 0):
        raise ValueError("security identifiers must be present and unique")
    if not (idx.equals(known_at.index) and membership.columns.equals(known_at.columns)):
        raise ValueError("membership and known_at must have identical labels")
    if not all(pd.api.types.is_bool_dtype(dtype) for dtype in membership.dtypes):
        raise ValueError("membership columns must use boolean dtype")

    reasons_by_id = {}
    eligible_by_id = {}
    for column in membership.columns:
        reasons = np.full(len(idx), "unknown_membership", dtype=object)
        mask = np.zeros(len(idx), dtype=bool)
        # A typed, timezone-aware timestamp column has already been checked by
        # pandas. Comparing its array to the close calendar preserves timezone
        # and subsecond semantics without constructing a Timestamp per cell.
        # Object columns retain the strict scalar path below, including the
        # rule that an unknown membership does not inspect its timestamp.
        known_column = known_at[column]
        if isinstance(known_column.dtype, pd.DatetimeTZDtype):
            present = membership[column].notna().to_numpy()
            known = known_column.notna().to_numpy()
            late = np.asarray(known_column.array > idx)
            member = membership[column].fillna(False).to_numpy(dtype=bool)
            reasons[present & ~known] = "missing_known_at"
            reasons[present & known & late] = "known_after_close"
            ready = present & known & ~late
            reasons[ready & member] = "known_member"
            reasons[ready & ~member] = "known_nonmember"
            mask = ready & member
            reasons_by_id[column] = reasons
            eligible_by_id[column] = mask
            continue
        for row, (timestamp, member, raw_known) in enumerate(zip(idx, membership[column], known_at[column])):
            if pd.isna(member):
                continue
            if pd.isna(raw_known):
                reasons[row] = "missing_known_at"
                continue
            try:
                known = pd.Timestamp(raw_known)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("known_at must contain valid timezone-aware timestamps") from exc
            if pd.isna(known) or known.tzinfo is None:
                raise ValueError("known_at must contain valid timezone-aware timestamps")
            if known > timestamp:
                reasons[row] = "known_after_close"
            elif bool(member):
                reasons[row] = "known_member"
                mask[row] = True
            else:
                reasons[row] = "known_nonmember"
        reasons_by_id[column] = reasons
        eligible_by_id[column] = mask
    return MembershipView(
        eligible=pd.DataFrame(eligible_by_id, index=idx),
        reason=pd.DataFrame(reasons_by_id, index=idx),
    )
