"""Regression checks against a small, deliberately scalar reference."""
import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.asof_raw_close import (
    RawCloseSelection, audit_raw_close_asof, select_raw_close_asof,
)
from research.high_quality_factors.research_runner import _frame_hash


def _scalar_reference(versions, calendar, ids):
    closes = pd.DataFrame(np.nan, index=calendar, columns=ids)
    trace = []
    for date in calendar:
        for name in ids:
            rows = versions[(versions.id == name) & (versions.price_date == date)
                            & (versions.known_at <= date)]
            stamp = revision = value = None
            reason = 'no_known_version'
            if not rows.empty:
                stamp = rows.known_at.max()
                latest = rows[rows.known_at == stamp]
                if len(latest) != 1:
                    reason = 'latest_timestamp_conflict'
                else:
                    row = latest.iloc[0]
                    revision = row.revision_id
                    if row.state != 'value':
                        reason = row.state
                    elif pd.isna(row.raw_close):
                        reason = 'missing_price'
                    elif not np.isfinite(row.raw_close) or row.raw_close <= 0:
                        reason = 'invalid_price'
                    else:
                        value, reason = float(row.raw_close), 'ok'
                        closes.at[date, name] = value
            trace.append({'price_date': date, 'id': name, 'known_at': stamp,
                          'revision_id': revision, 'raw_close': value, 'reason': reason})
    return RawCloseSelection(closes, pd.DataFrame(trace))


def _fixture(seed):
    rng = np.random.default_rng(seed)
    calendar = pd.DatetimeIndex(['2023-11-22 16:00', '2023-11-24 13:00',
                                 '2024-03-11 16:00'], tz='America/New_York')
    ids = pd.Index(['D', 'A', 'X', 'B'])
    rows = []
    for date in calendar:
        for name in ids:
            for version in range(rng.integers(4)):
                state = rng.choice(['value', 'missing', 'withdrawn'])
                price = float(rng.choice([2., 0., -1., np.nan, np.inf])) if state == 'value' else np.nan
                rows.append((name, date.tz_convert('UTC'),
                             (date + pd.Timedelta(hours=int(rng.choice([0, 0, 1])))).tz_convert('UTC'),
                             str(version), state, price))
    versions = pd.DataFrame(rows, columns=['id', 'price_date', 'known_at', 'revision_id', 'state', 'raw_close'])
    for name in ('price_date', 'known_at'):
        versions[name] = pd.to_datetime(versions[name], utc=True)
    versions['raw_close'] = versions['raw_close'].astype(float)
    return versions, calendar, ids


def test_batch_selector_and_auditor_match_independent_scalar_reference():
    for seed in range(50):
        versions, calendar, ids = _fixture(seed)
        expected = _scalar_reference(versions, calendar, ids)
        actual = select_raw_close_asof(versions, calendar, ids)
        assert _frame_hash(actual.closes) == _frame_hash(expected.closes)
        assert _frame_hash(actual.trace) == _frame_hash(expected.trace)
        receipt = audit_raw_close_asof(versions, calendar, ids, actual)
        assert receipt['cells_checked'] == len(calendar) * len(ids)
        assert receipt['source_completeness'] == 'unknown'


def test_batch_auditor_rejects_changed_trace_and_close_values():
    versions, calendar, ids = _fixture(3)
    selected = select_raw_close_asof(versions, calendar, ids)
    for field in ('known_at', 'revision_id', 'raw_close', 'reason'):
        trace = selected.trace.copy()
        if field == 'known_at':
            trace.at[0, field] = pd.Timestamp('2020-01-01', tz='UTC')
        elif field == 'raw_close':
            trace.at[0, field] = 999.
        else:
            trace.at[0, field] = 'forged'
        with pytest.raises(ValueError, match='audit mismatch'):
            audit_raw_close_asof(versions, calendar, ids, RawCloseSelection(selected.closes, trace))
    closes = selected.closes.copy()
    closes.iat[0, 0] = 999.
    with pytest.raises(ValueError, match='audit mismatch'):
        audit_raw_close_asof(versions, calendar, ids, RawCloseSelection(closes, selected.trace))


def test_hand_calculated_states_and_all_late_versions():
    date = pd.Timestamp('2024-11-29 13:00', tz='America/New_York')
    calendar = pd.DatetimeIndex([date])
    ids = pd.Index(['valid', 'conflict', 'withdrawn', 'missing', 'bad', 'late'])
    versions = pd.DataFrame([
        ('valid', date, date, 'a', 'value', 12.),
        ('conflict', date, date, 'b1', 'value', 3.),
        ('conflict', date, date, 'b2', 'value', 3.),
        ('withdrawn', date, date, 'c', 'withdrawn', np.nan),
        ('missing', date, date, 'd', 'missing', np.nan),
        ('bad', date, date, 'e', 'value', np.inf),
        ('late', date, date + pd.Timedelta(seconds=1), 'f', 'value', 4.),
    ], columns=['id', 'price_date', 'known_at', 'revision_id', 'state', 'raw_close'])
    selected = select_raw_close_asof(versions, calendar, ids)
    assert selected.trace.reason.tolist() == [
        'ok', 'latest_timestamp_conflict', 'withdrawn', 'missing', 'invalid_price', 'no_known_version']
    assert selected.closes.at[date, 'valid'] == 12.
    assert selected.closes.loc[date, ids[1:]].isna().all()
    assert audit_raw_close_asof(versions, calendar, ids, selected)['cells_checked'] == 6

    only_late = versions[versions.id == 'late'].copy()
    empty_selection = select_raw_close_asof(only_late, calendar, pd.Index(['late']))
    assert empty_selection.trace.to_dict('records')[0]['known_at'] is None
    assert empty_selection.trace.to_dict('records')[0]['raw_close'] is None
    assert audit_raw_close_asof(only_late, calendar, pd.Index(['late']), empty_selection)['cells_checked'] == 1


def test_wide_positive_prices_that_cannot_be_represented_fail_closed():
    if np.finfo(np.longdouble).max <= np.finfo(np.float64).max:
        pytest.skip('this platform has no wider floating-point range')
    date = pd.Timestamp('2024-01-02 16:00', tz='America/New_York')
    calendar, ids = pd.DatetimeIndex([date]), pd.Index(['huge', 'tiny'])
    versions = pd.DataFrame({
        'id': ids, 'price_date': [date, date], 'known_at': [date, date],
        'revision_id': ['v', 'v'], 'state': ['value', 'value'],
        'raw_close': np.array([np.finfo(np.longdouble).max, np.finfo(np.longdouble).tiny], dtype=np.longdouble),
    })
    selection = select_raw_close_asof(versions, calendar, ids)
    assert selection.trace.reason.tolist() == ['invalid_price', 'invalid_price']
    assert selection.closes.isna().all().all()
    assert audit_raw_close_asof(versions, calendar, ids, selection)['cells_checked'] == 2
