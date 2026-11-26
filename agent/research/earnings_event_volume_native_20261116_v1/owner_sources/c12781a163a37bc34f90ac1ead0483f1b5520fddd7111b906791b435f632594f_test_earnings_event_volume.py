"""Causality/session/unit admission checks for source-shaped event-volume inputs."""
from copy import deepcopy
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.earnings_event_volume import earnings_event_volume_inputs
from src.factors.registry import Registry


def fixture():
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2024-12-31')
    days = cal.sessions_in_range('2023-01-03', '2023-12-29')
    values = np.arange(len(days), dtype=float)+100
    volume = pd.DataFrame({'A.US': values, 'B.US': values*2}, index=days)
    anchor = days[100]
    decision = days[110]
    accepted = pd.Timestamp(str(anchor.date())+'T13:00:00Z')
    row = dict(decision=str(decision.date()), known_at=(accepted+pd.Timedelta(hours=1)).isoformat(),
               accession='0000000001-23-000001', issuer_cik='0000000001',
               report_date=str(anchor.date()), window_close_utc=cal.session_close(days[102]).isoformat())
    selected = {'A.US': [row]}
    clocks = pd.Series([cal.session_close(decision)+pd.Timedelta(minutes=5)],
                       index=pd.DatetimeIndex([decision]))
    return cal, volume, selected, clocks


def test_exact_source_offsets_include_both_ends_and_exclude_gap():
    _, volume, selected, clocks = fixture()
    result = earnings_event_volume_inputs(volume, selected, clocks, [])
    proof = result['ledger'][0]
    assert proof['status'] == 'known'
    assert proof['reference_mean'] == pytest.approx((137+192)/2)
    assert proof['event_mean'] == pytest.approx(200)
    assert len(proof['reference_sessions']) == 56 and len(proof['event_sessions']) == 3
    assert proof['reference_sessions'][0] == str(volume.index[37].date())
    assert proof['reference_sessions'][-1] == str(volume.index[92].date())
    assert result['ledger'][1]['reason'] == 'no_original_selected_event'
    inputs = dict(close=pd.DataFrame(100., index=clocks.index, columns=volume.columns), **result['panel'])
    raw = Registry().compute('core_earnings_event_volume', inputs)
    assert raw.iloc[0, 0] == pytest.approx(200/164.5-1)
    assert pd.isna(raw.iloc[0, 1])


@pytest.mark.parametrize('offset', [-63, -8, -1, 0, 1])
@pytest.mark.parametrize('bad', [np.nan, np.inf, -1.])
def test_any_required_bad_volume_is_unknown_without_older_event(offset, bad):
    _, volume, selected, clocks = fixture()
    volume.iloc[100+offset, 0] = bad
    result = earnings_event_volume_inputs(volume, selected, clocks, [])
    assert result['ledger'][0]['reason'] == 'missing_or_invalid_daily_volume'
    assert result['panel']['event_share_volume_mean'].isna().all().all()


def test_unused_gap_is_not_an_extra_volume_requirement():
    _, volume, selected, clocks = fixture()
    volume.iloc[95, 0] = np.nan
    assert earnings_event_volume_inputs(volume, selected, clocks, [])['ledger'][0]['status'] == 'known'


def test_zero_reference_is_not_zero_signal_and_zero_event_is_valid():
    _, volume, selected, clocks = fixture()
    volume.iloc[37:93, 0] = 0
    assert earnings_event_volume_inputs(volume, selected, clocks, [])['ledger'][0]['reason'] == 'zero_reference_or_nonfinite_ratio'
    volume.iloc[37:93, 0] = 100
    volume.iloc[99:102, 0] = 0
    result = earnings_event_volume_inputs(volume, selected, clocks, [])
    assert result['ledger'][0]['status'] == 'known' and result['ledger'][0]['event_mean'] == 0


@pytest.mark.parametrize('offset', [-63, -5, 1])
def test_known_unit_event_across_entire_span_blocks(offset):
    _, volume, selected, clocks = fixture()
    events = [dict(symbol='A.US', date=str(volume.index[100+offset].date()))]
    assert earnings_event_volume_inputs(volume, selected, clocks, events)['ledger'][0]['reason'] == 'crossed_known_unit_event'


def test_outside_unit_events_and_other_symbol_do_not_block():
    _, volume, selected, clocks = fixture()
    events = [dict(symbol='A.US', date=str(volume.index[102].date())),
              dict(symbol='B.US', date=str(volume.index[100].date()))]
    assert earnings_event_volume_inputs(volume, selected, clocks, events)['ledger'][0]['status'] == 'known'


def test_uncompleted_plus_one_volume_cannot_be_used():
    cal, volume, selected, _ = fixture()
    day = volume.index[100]
    row = selected['A.US'][0]; row['decision'] = str(day.date())
    row['window_close_utc'] = cal.session_close(day).isoformat()
    clocks = pd.Series([cal.session_close(day)+pd.Timedelta(minutes=5)], index=pd.DatetimeIndex([day]))
    assert earnings_event_volume_inputs(volume, selected, clocks, [])['ledger'][0]['reason'] == 'event_volume_not_completed'


def test_late_original_event_and_unfinished_original_selection_stay_unknown():
    cal, volume, selected, clocks = fixture()
    selected['A.US'][0]['window_close_utc'] = cal.session_close(volume.index[120]).isoformat()
    assert earnings_event_volume_inputs(volume, selected, clocks, [])['ledger'][0]['reason'] == 'original_event_not_yet_admissible'


def test_missing_daily_session_cannot_shift_offsets():
    _, volume, selected, clocks = fixture()
    with pytest.raises(ValueError, match='Complete XNYS'):
        earnings_event_volume_inputs(volume.drop(volume.index[70]), selected, clocks, [])


@pytest.mark.parametrize('field,value', [('issuer_cik','1'), ('accession','bad'),
                                       ('known_at','2023-05-26T14:00:00')])
def test_source_clock_or_identity_conflicts_rejected(field, value):
    _, volume, selected, clocks = fixture()
    selected['A.US'][0][field] = value
    with pytest.raises(ValueError):
        earnings_event_volume_inputs(volume, selected, clocks, [])


def test_duplicate_selection_rejected():
    _, volume, selected, clocks = fixture()
    selected['A.US'].append(deepcopy(selected['A.US'][0]))
    with pytest.raises(ValueError, match='One original'):
        earnings_event_volume_inputs(volume, selected, clocks, [])


def test_reported_event_date_is_not_used_as_acceptance_or_release_date():
    _, volume, selected, clocks = fixture()
    before = earnings_event_volume_inputs(volume, selected, clocks, [])
    selected['A.US'][0]['report_date'] = '2023-03-31'
    after = earnings_event_volume_inputs(volume, selected, clocks, [])
    for key in before['panel']:
        pd.testing.assert_frame_equal(before['panel'][key], after['panel'][key], check_exact=True)
    assert before['ledger'][0]['anchor'] == after['ledger'][0]['anchor']
    assert after['ledger'][0]['legacy_event_report_date'] == '2023-03-31'


def test_future_values_events_and_truncation_leave_actual_prefix_exact():
    _, volume, selected, clocks = fixture()
    original = earnings_event_volume_inputs(volume, selected, clocks, [])['panel']
    changed = volume.copy(); changed.loc[changed.index > clocks.index[-1]] *= 99
    future = [dict(symbol='A.US', date=str(volume.index[150].date()))]
    modified = earnings_event_volume_inputs(changed, selected, clocks, future)['panel']
    short = earnings_event_volume_inputs(volume.loc[:clocks.index[-1]], selected, clocks, [])['panel']
    for key in original:
        pd.testing.assert_frame_equal(original[key], modified[key], check_exact=True)
        pd.testing.assert_frame_equal(original[key], short[key], check_exact=True)


def test_weekend_acceptance_anchors_next_session_with_its_own_completed_volume():
    cal, volume, selected, clocks = fixture()
    monday = next(d for d in volume.index[70:100] if d.dayofweek == 0)
    saturday = monday-pd.Timedelta(days=2)
    row = selected['A.US'][0]
    row.update(report_date=str(saturday.date()), known_at=str(saturday.date())+'T15:00:00Z')
    result = earnings_event_volume_inputs(volume, selected, clocks, [])
    assert result['ledger'][0]['anchor'] == str(monday.date())


def test_registry_zero_negative_unknown_and_extreme_inputs():
    index = pd.date_range('2023-01-01', periods=6)
    event = pd.DataFrame({'A': [0, 200, -1, np.nan, 1e308, 100]}, index=index)
    ref = pd.DataFrame({'A': [100, 100, 100, 100, 1e-308, 0]}, index=index)
    result = Registry().compute('core_earnings_event_volume', dict(close=ref*0+100,
                    event_share_volume_mean=event, reference_share_volume_mean=ref))
    assert result.iloc[:2, 0].tolist() == [-1, 1]
    assert result.iloc[2:, 0].isna().all()
