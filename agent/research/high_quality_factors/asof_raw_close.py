"""Unadmitted raw closing-price versions selected at each session close.

A source's known_at is a caller assertion. This module cannot establish
publication history, source completeness, security identity or price rights.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass
class RawCloseSelection:
    closes: pd.DataFrame
    trace: pd.DataFrame


def _validate(versions, calendar, ids):
    required = {'id', 'price_date', 'known_at', 'revision_id', 'state', 'raw_close'}
    if not isinstance(versions, pd.DataFrame) or not versions.columns.is_unique or set(versions.columns) != required:
        raise ValueError('raw close versions require the exact version schema')
    if (not isinstance(calendar, pd.DatetimeIndex) or calendar.tz is None or not len(calendar)
            or calendar.hasnans or not calendar.is_unique or not calendar.is_monotonic_increasing):
        raise ValueError('calendar must be sorted unique timezone-aware closes')
    if not isinstance(ids, pd.Index) or not ids.is_unique or not len(ids) or any(not isinstance(x, str) or not x for x in ids):
        raise ValueError('IDs must be unique nonempty strings')
    for name in ('price_date', 'known_at'):
        if not isinstance(versions[name].dtype, pd.DatetimeTZDtype) or versions[name].isna().any():
            raise ValueError('version timestamps must be timezone-aware and nonmissing')
    if (not pd.api.types.is_numeric_dtype(versions.raw_close.dtype)
            or pd.api.types.is_bool_dtype(versions.raw_close.dtype)
            or pd.api.types.is_complex_dtype(versions.raw_close.dtype)):
        raise ValueError('raw close must have a real numeric dtype')
    if (not versions.id.isin(ids).all() or not versions.price_date.isin(calendar).all()
            or any(not isinstance(x, str) or not x for x in versions.id)
            or any(not isinstance(x, str) or not x for x in versions.revision_id)
            or any(x not in ('value', 'missing', 'withdrawn') for x in versions.state)):
        raise ValueError('invalid version identifier, price session or state')
    if (versions.known_at < versions.price_date).any():
        raise ValueError('final closing price cannot be known before session close')
    if versions.loc[versions.state.isin(['missing', 'withdrawn']), 'raw_close'].notna().any():
        raise ValueError('missing or withdrawn state cannot carry a price')


def select_raw_close_asof(versions, calendar, ids):
    """Choose newest version no later than the relevant day's close.

    Conflicting latest timestamps, withdrawals, missing values and unavailable
    versions become NaN, never retrospective fills. Trace covers every cell.
    """
    _validate(versions, calendar, ids)
    # _validate requires known_at >= price_date; thus the only available
    # final-close observations are exactly at that close. Duplicates at that
    # instant are conflicts even if their values happen to agree. Work with
    # columns rather than one Python DataFrame per (date, security).
    rows = versions.loc[versions.known_at == versions.price_date].copy()
    rows['_count'] = rows.groupby(['price_date', 'id'], sort=False, observed=True)['id'].transform('size')
    grid = pd.MultiIndex.from_product([calendar, ids], names=['price_date', 'id'])
    chosen = rows.drop_duplicates(['price_date', 'id']).set_index(['price_date', 'id']).reindex(grid)
    present = chosen['_count'].notna().to_numpy()
    conflict = chosen['_count'].fillna(0).to_numpy() > 1
    single = present & ~conflict
    state = chosen['state'].to_numpy(dtype=object)
    source_price = chosen['raw_close']
    price_missing = source_price.isna().to_numpy()
    price_finite = np.isfinite(source_price).fillna(False).to_numpy(dtype=bool)
    price_positive = (source_price > 0).fillna(False).to_numpy(dtype=bool)
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        price = source_price.to_numpy(dtype=float, na_value=np.nan)
    is_value = single & (state == 'value')
    # The replay stores float64. A finite positive wider input can overflow to
    # infinity or underflow to zero during conversion, neither of which is a
    # usable execution/mark price. Treat it as invalid rather than "ok".
    valid = is_value & price_finite & price_positive & np.isfinite(price) & (price > 0)
    reason = np.full(len(grid), 'no_known_version', dtype=object)
    reason[conflict] = 'latest_timestamp_conflict'
    reason[single & (state == 'missing')] = 'missing'
    reason[single & (state == 'withdrawn')] = 'withdrawn'
    reason[is_value & price_missing] = 'missing_price'
    reason[is_value & ~price_missing & ~valid] = 'invalid_price'
    reason[valid] = 'ok'
    values = np.where(valid, price, np.nan)
    revisions = chosen['revision_id'].astype(object).where(single, None)
    trace = grid.to_frame(index=False)
    trace['known_at'] = (chosen['known_at'].reset_index(drop=True) if present.any()
                         else np.full(len(grid), None, dtype=object))
    trace['revision_id'] = revisions.reset_index(drop=True)
    # Preserve the original all-missing trace's object dtype and None values.
    trace['raw_close'] = values if valid.any() else np.full(len(grid), None, dtype=object)
    trace['reason'] = reason
    out = pd.DataFrame(values.reshape(len(calendar), len(ids)), index=calendar, columns=ids)
    return RawCloseSelection(out, trace)


def audit_raw_close_asof(versions, calendar, ids, selection):
    """Independently reconstruct each cell by direct filtering, not selector groups."""
    _validate(versions, calendar, ids)
    if not isinstance(selection, RawCloseSelection) or not selection.closes.index.equals(calendar) or not selection.closes.columns.equals(ids):
        raise ValueError('close selection does not align with calendar and IDs')
    trace = selection.trace
    columns = ['price_date', 'id', 'known_at', 'revision_id', 'raw_close', 'reason']
    if not isinstance(trace, pd.DataFrame) or list(trace.columns) != columns or len(trace) != len(calendar) * len(ids):
        raise ValueError('close trace must cover each cell exactly')
    if trace.duplicated(['price_date', 'id']).any():
        raise ValueError('duplicate close trace cell')
    indexed = trace.set_index(['price_date', 'id'])
    grid = pd.MultiIndex.from_product([calendar, ids], names=['price_date', 'id'])
    if not grid.isin(indexed.index).all():
        raise ValueError('missing close trace cell')
    observed = indexed.reindex(grid)
    # Independently reconstruct using a grouped aggregate over all supplied
    # versions, then compare every traced and panel cell. This does not call
    # the selector or consume its intermediates. Validation excludes early
    # observations, and late ones cannot be available at their session close.
    available = versions.loc[versions.known_at <= versions.price_date]
    expected = available.groupby(['price_date', 'id'], sort=False, observed=True).agg(
        count=('state', 'size'), stamp=('known_at', 'first'), state=('state', 'first'),
        revision=('revision_id', 'first'), price=('raw_close', 'first')).reindex(grid)
    present = expected['count'].notna().to_numpy()
    conflict = expected['count'].fillna(0).to_numpy() > 1
    single = present & ~conflict
    state = expected['state'].to_numpy(dtype=object)
    source_price = expected['price']
    price_missing = source_price.isna().to_numpy()
    price_finite = np.isfinite(source_price).fillna(False).to_numpy(dtype=bool)
    price_positive = (source_price > 0).fillna(False).to_numpy(dtype=bool)
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        price = source_price.to_numpy(dtype=float, na_value=np.nan)
    is_value = single & (state == 'value')
    valid = is_value & price_finite & price_positive & np.isfinite(price) & (price > 0)
    reasons = np.full(len(grid), 'no_known_version', dtype=object)
    reasons[conflict] = 'latest_timestamp_conflict'
    reasons[single & (state == 'missing')] = 'missing'
    reasons[single & (state == 'withdrawn')] = 'withdrawn'
    reasons[is_value & price_missing] = 'missing_price'
    reasons[is_value & ~price_missing & ~valid] = 'invalid_price'
    reasons[valid] = 'ok'
    expected_values = pd.Series(np.where(valid, price, np.nan), index=grid)
    expected_revision = expected['revision'].astype(object).where(single, None)

    def same(left, right):
        return (left.eq(right).fillna(False) | (left.isna() & right.isna())).to_numpy(dtype=bool)

    panel_values = pd.Series(selection.closes.to_numpy().reshape(-1), index=grid)
    matches = ((observed['reason'].to_numpy(dtype=object) == reasons)
               & same(observed['known_at'], expected['stamp'])
               & same(observed['revision_id'], expected_revision)
               & same(observed['raw_close'], expected_values)
               & same(panel_values, expected_values))
    if not matches.all():
        day, name = grid[np.flatnonzero(~matches)[0]]
        raise ValueError(f'raw close as-of audit mismatch for {day} {name}')
    counts = pd.Series(reasons).value_counts(sort=False).to_dict()
    return {'selection_conformance': 'pass', 'cells_checked': len(trace), 'reasons': counts,
            'source_completeness': 'unknown', 'publication_times': 'unverified',
            'meaning': 'conditional selection arithmetic only; never source admission'}
