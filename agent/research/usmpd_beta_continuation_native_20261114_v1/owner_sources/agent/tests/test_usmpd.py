import numpy as np
import pandas as pd
import pytest

from backtest.loaders.usmpd import (KINDS, RATES, RETURNS, load_usmpd_workbook,
    normalize_usmpd_sheets, usmpd_observations_at, _contains_formula)

HASH = 'a'*64
CAPTURE = '2026-11-14T12:00:00Z'


def sheets():
    result = {}
    for kind in KINDS:
        flags = dict(SEP=1, Unscheduled=0) if kind in ('Statements', 'Monetary Events') else {}
        if kind == 'Monetary Events': flags['PC'] = 1
        row = dict(Date=pd.Timestamp('2023-05-03'),
            date_time=pd.Timestamp('2023-05-03 14:30' if kind == 'Press Conferences' else '2023-05-03 14:00'),
            **flags, **dict.fromkeys((*RATES, *RETURNS), .01))
        row['MP1'] = 0.
        result[kind] = pd.DataFrame([row])
    return result


def normalize(data=None, **kw):
    return normalize_usmpd_sheets(sheets() if data is None else data,
        source_sha256=HASH, captured_at=CAPTURE, **kw)


def test_actual_capture_is_default_and_retrospective_requires_explicit_switch():
    raw = normalize()
    assert usmpd_observations_at(raw, as_of='2023-06-01T20:00:00Z').empty
    now = usmpd_observations_at(raw, as_of=CAPTURE)
    assert len(now) == 4*len((*RATES, *RETURNS)) and not now.counterfactual_event_clock.any()
    past = usmpd_observations_at(raw, as_of='2023-06-01T20:00:00Z', counterfactual_event_clock=True)
    assert len(past) == len(raw) and past.counterfactual_event_clock.all()
    assert not past.historical_first_seen_certified.any()


def test_completed_event_windows_delay_and_distinct_press_clock():
    raw = normalize()
    # Statement/minutes end14:20+60min; press/combined end15:30+60min EDT.
    before = usmpd_observations_at(raw, as_of='2023-05-03T19:19:59Z', counterfactual_event_clock=True)
    assert before.empty
    during = usmpd_observations_at(raw, as_of='2023-05-03T19:20:00Z', counterfactual_event_clock=True)
    assert set(during.event_kind) == {'Statements', 'Minutes'}
    assert len(usmpd_observations_at(raw, as_of='2023-05-03T20:29:59Z', counterfactual_event_clock=True)) == len(during)
    assert len(usmpd_observations_at(raw, as_of='2023-05-03T20:30:00Z', counterfactual_event_clock=True)) == len(raw)


def test_units_zero_missing_and_overlapping_events_are_not_independent_shocks():
    data = sheets(); data['Statements'].loc[0, 'ED4'] = np.nan
    raw = normalize(data)
    assert raw.loc[raw.instrument.eq('MP1'), 'value_known'].all()
    assert raw.loc[raw.instrument.eq('MP1'), 'value'].eq(0).all()
    missing = raw[raw.event_kind.eq('Statements') & raw.instrument.eq('ED4')].iloc[0]
    assert not missing.value_known and pd.isna(missing.value)
    assert raw.loc[raw.instrument.eq('ED4'), 'unit'].eq('percentage_points').all()
    assert raw.loc[raw.instrument.eq('SP500'), 'unit'].eq('percent_return').all()
    assert raw[raw.event_kind.ne('Minutes')].communication_group_id.nunique() == 1
    assert raw.event_id.nunique() == 4


def test_future_mutation_and_truncation_leave_actual_prefix_unchanged():
    data = sheets(); baseline = normalize(data)
    cutoff = '2023-06-01T20:00:00Z'
    for kind in KINDS:
        future = data[kind].copy()
        future['Date'] += pd.Timedelta(days=35)
        future['date_time'] += pd.Timedelta(days=35)
        future[list(RATES)] = -999.
        data[kind] = pd.concat([data[kind], future], ignore_index=True)
    actual = usmpd_observations_at(normalize(data), as_of=cutoff, counterfactual_event_clock=True)
    expected = usmpd_observations_at(baseline, as_of=cutoff, counterfactual_event_clock=True)
    pd.testing.assert_frame_equal(actual, expected, check_exact=True)


def test_winter_timezone():
    data = sheets()
    for kind in KINDS:
        data[kind]['Date'] -= pd.Timedelta(days=90)
        data[kind]['date_time'] -= pd.Timedelta(days=90)
    assert normalize(data).event_at.iloc[0].hour == 19


def test_combined_without_press_uses_statement_window():
    data = sheets()
    for kind in ('Statements', 'Monetary Events', 'Minutes'):
        other = data[kind].copy()
        other['Date'] += pd.Timedelta(days=35)
        other['date_time'] += pd.Timedelta(days=35)
        if kind == 'Monetary Events': other['PC'] = 0
        data[kind] = pd.concat([data[kind], other], ignore_index=True)
    raw = normalize(data)
    row = raw[raw.event_kind.eq('Monetary Events') & raw.event_at.eq(pd.Timestamp('2023-06-07T18:00:00Z'))].iloc[0]
    assert row.window_end_at == pd.Timestamp('2023-06-07T18:20:00Z')
    assert row.modeled_available_at == pd.Timestamp('2023-06-07T19:20:00Z')


def test_source_capture_cannot_contain_future_completed_window():
    with pytest.raises(ValueError):
        normalize_usmpd_sheets(sheets(), source_sha256=HASH, captured_at='2023-05-03T18:45:00Z')


@pytest.mark.parametrize('change', ['schema', 'date_mismatch', 'duplicate', 'naive_strings',
    'flag', 'numeric_string', 'boolean_value', 'infinite', 'press_mismatch', 'press_before', 'unordered'])
def test_ambiguous_or_corrupt_input_rejects(change):
    data = sheets(); frame = data['Statements']
    if change == 'schema': data['Statements'] = frame.drop(columns='ED4')
    elif change == 'date_mismatch': frame.loc[0, 'Date'] += pd.Timedelta(days=1)
    elif change == 'duplicate': data['Statements'] = pd.concat([frame, frame])
    elif change == 'naive_strings': frame['date_time'] = frame.date_time.astype(str)
    elif change == 'flag': frame.loc[0, 'SEP'] = 2
    elif change == 'numeric_string': frame['ED4'] = '0.1'
    elif change == 'boolean_value': frame['ED4'] = True
    elif change == 'infinite': frame['ED4'] = np.inf
    elif change == 'press_mismatch': data['Monetary Events'].loc[0,'PC'] = 0
    elif change == 'press_before': data['Press Conferences'].loc[0,'date_time'] -= pd.Timedelta(hours=1)
    else: data['Statements'] = pd.concat([frame, frame.assign(Date=pd.Timestamp('2023-05-02'),date_time=pd.Timestamp('2023-05-02 14:00'))])
    with pytest.raises(ValueError): normalize(data)


@pytest.mark.parametrize('delay', [-1, True, 1.5, 1441])
def test_invalid_processing_delay_rejects(delay):
    with pytest.raises(ValueError): normalize(processing_minutes=delay)


def test_naive_query_and_capture_or_bad_hash_reject():
    with pytest.raises(ValueError): usmpd_observations_at(normalize(), as_of='2023-05-03')
    with pytest.raises(ValueError): normalize_usmpd_sheets(sheets(), source_sha256='wrong', captured_at=CAPTURE)
    with pytest.raises(ValueError): normalize_usmpd_sheets(sheets(), source_sha256=HASH, captured_at='2026-11-14')
    with pytest.raises(ValueError): normalize_usmpd_sheets(sheets(), source_sha256=HASH, captured_at='2023-01-01T00:00:00Z')
    with pytest.raises(ValueError): usmpd_observations_at(normalize(), as_of=CAPTURE, counterfactual_event_clock='yes')


def test_unpinned_workbook_bytes_reject_before_parsing(tmp_path):
    path = tmp_path/'bad.xlsx'; path.write_bytes(b'not an xlsx')
    with pytest.raises(ValueError): load_usmpd_workbook(path, expected_sha256=HASH, captured_at=CAPTURE)


def test_actual_formula_elements_reject_and_first_page_footer_is_harmless():
    start = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    assert not _contains_formula((start+'<headerFooter><firstHeader/><firstFooter/></headerFooter></worksheet>').encode())
    assert _contains_formula((start+'<sheetData><row><c><f>1+1</f><v>2</v></c></row></sheetData></worksheet>').encode())
