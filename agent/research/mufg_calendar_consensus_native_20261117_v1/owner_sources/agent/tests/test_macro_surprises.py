"""Information-set and measurement tests, not synthetic profitability evidence."""
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.macro_surprises import (
    FORECAST_FIELDS, RELEASE_FIELDS, admit_macro_surprises, monthly_macro_surprise_states,
)


def monthly(actual_rows, forecast_rows, decisions):
    return monthly_macro_surprise_states(pd.DataFrame(actual_rows, columns=RELEASE_FIELDS),
        pd.DataFrame(forecast_rows, columns=FORECAST_FIELDS), pd.to_datetime(decisions),
        series_id='CPI_CORE', forecast_source_id='survey', forecast_statistic='median')


def test_monthly_states_actual_exchange_close_and_latest_missing_forecast_no_fallback():
    old = actual(release_id='CPI_CORE:2024-01', reference_period='2024-01',
        published_at='2024-02-13T13:30:00Z', available_at='2024-02-13T14:30:00Z', value=3.9)
    estimate = forecast(release_id='CPI_CORE:2024-01', reference_period='2024-01', value=3.7,
        published_at='2024-02-12T17:00:00Z', available_at='2024-02-12T18:00:00Z')
    result = monthly([old, actual()], [estimate], ['2024-02-29', '2024-03-28'])
    assert bool(result.iloc[0].state_known) and bool(result.iloc[0].risk_high)
    assert result.iloc[0].decision_at == pd.Timestamp('2024-02-29T21:00:00Z')
    assert result.iloc[1].release_id == actual()['release_id']
    assert not bool(result.iloc[1].state_known)
    assert result.iloc[1].status == 'unknown_no_pre_release_forecast'


def test_monthly_states_zero_sign_unknown_reference_and_future_invariance():
    a, f = actual(value=3.7), forecast(value=3.7)
    result = monthly([a], [f], ['2024-03-28', '2024-04-30'])
    assert bool(result.iloc[0].state_known) and not bool(result.iloc[0].risk_high)
    assert result.iloc[1].status == 'unknown_expected_monthly_reference'
    later = actual(release_id='CPI_CORE:2024-03', reference_period='2024-03', value=-999,
        published_at='2024-04-10T12:30:00Z', available_at='2024-04-10T13:30:00Z')
    expected = monthly([a], [f], ['2024-03-28'])
    pd.testing.assert_frame_equal(expected, monthly([a, later], [f], ['2024-03-28']))
    for decisions in [['2024-03-27'], ['2024-03-29'], ['2024-03-28', '2024-03-28']]:
        with pytest.raises(ValueError):
            monthly([a], [f], decisions)
    with pytest.raises(ValueError):
        monthly([a, actual(release_id='different_same_period')], [f], ['2024-03-28'])


def actual(**changes):
    row = dict(
        release_id="CPI_CORE_YOY:2024-02", series_id="CPI_CORE", reference_period="2024-02",
        unit="percent", transformation="YoY", seasonal_adjustment="NSA", value=3.8,
        version_id="original", release_stage="initial", published_at="2024-03-12T08:30:00-04:00",
        available_at="2024-03-12T09:30:00-04:00", source_url="https://example.org/actual",
        content_sha256="a" * 64,
    )
    row.update(changes)
    return row


def forecast(**changes):
    row = {k: v for k, v in actual().items() if k != "release_stage"}
    row.update(value=3.7, version_id="survey_1", forecast_source_id="survey", forecast_statistic="median",
               published_at="2024-03-11T18:00:00Z", available_at="2024-03-11T18:01:00Z",
               source_url="https://example.org/consensus", content_sha256="b" * 64)
    row.update(changes)
    return row


def admit(actual_rows=None, forecast_rows=None, **changes):
    args = dict(as_of="2024-03-12T13:30:00Z", forecast_source_id="survey", forecast_statistic="median")
    args.update(changes)
    return admit_macro_surprises(
        pd.DataFrame([actual()] if actual_rows is None else actual_rows, columns=RELEASE_FIELDS),
        pd.DataFrame([forecast()] if forecast_rows is None else forecast_rows, columns=FORECAST_FIELDS),
        **args,
    )


def test_raw_difference_latest_pre_release_snapshot_and_named_provider():
    rows = [forecast(), forecast(value=3.6, version_id="survey_2", available_at="2024-03-12T12:29:59Z"),
            forecast(value=-90, forecast_source_id="other"), forecast(value=20, forecast_statistic="mean")]
    result = admit(forecast_rows=rows).iloc[0]
    assert result.surprise == pytest.approx(.2)
    assert result.forecast_version_id == "survey_2"
    assert result.surprise_known and result.actual_content_sha256 == "a" * 64


@pytest.mark.parametrize("clock", ["2024-03-12T12:30:00Z", "2024-03-12T13:00:00Z"])
def test_forecast_at_publication_or_in_processing_buffer_is_too_late(clock):
    result = admit(forecast_rows=[forecast(available_at=clock)]).iloc[0]
    assert result.status == "unknown_no_pre_release_forecast"
    assert np.isnan(result.surprise) and not result.surprise_known


def test_initial_release_available_boundary_and_explicit_timezone():
    assert admit(as_of="2024-03-12T13:29:59Z").empty
    assert admit(as_of="2024-03-12T13:30:00Z").surprise_known.all()
    with pytest.raises(ValueError, match="timezone"):
        admit(as_of="2024-03-12T13:30:00")


@pytest.mark.parametrize("field,new", [
    ("series_id", "CPI_HEADLINE"), ("reference_period", "2024Q1"),
    ("unit", "fraction"), ("transformation", "MoM"), ("seasonal_adjustment", "SA"),
])
def test_measurement_mismatch_is_unknown_without_older_forecast_fallback(field, new):
    result = admit(forecast_rows=[forecast(), forecast(
        **{field: new}, version_id="new", available_at="2024-03-12T12:00:00Z")]).iloc[0]
    assert result.status == "unknown_measurement_mismatch:" + field
    assert result.forecast_version_id == "new" and np.isnan(result.surprise)


def test_missing_consensus_is_unknown_not_zero_or_latest_actual():
    result = admit(forecast_rows=[]).iloc[0]
    assert result.status == "unknown_no_pre_release_forecast"
    assert result.actual_value == 3.8 and np.isnan(result.forecast_value)
    assert not result.surprise_known and np.isnan(result.surprise)
    assert admit(actual_rows=[], forecast_rows=[]).empty


@pytest.mark.parametrize("value", [None, np.nan, np.inf, "", "NA", True])
def test_nonfinite_latest_consensus_never_resurrects_older_value(value):
    result = admit(forecast_rows=[forecast(), forecast(
        value=value, version_id="new", available_at="2024-03-12T12:00:00Z")]).iloc[0]
    assert result.status == "unknown_forecast_value" and np.isnan(result.surprise)


def test_nonfinite_initial_actual_and_zero_negative_valid_values():
    assert admit(actual_rows=[actual(value=None)]).status.iloc[0] == "unknown_initial_actual_value"
    result = admit(actual_rows=[actual(value=-.1)], forecast_rows=[forecast(value=0)]).iloc[0]
    assert result.surprise_known and result.surprise == -.1


def test_revised_actual_cannot_replace_initial_and_future_prefix_is_invariant():
    old = admit()
    revision = actual(value=99, version_id="revised", release_stage="revision",
                      published_at="2024-03-13T12:30:00Z", available_at="2024-03-13T13:30:00Z")
    future = actual(release_id="future", value=90, published_at="2024-04-12T12:30:00Z",
                    available_at="2024-04-12T13:30:00Z")
    post_release = forecast(value=-999, version_id="future", published_at="2024-03-12T14:00:00Z",
                            available_at="2024-03-12T14:01:00Z")
    pd.testing.assert_frame_equal(old, admit([actual(), revision, future], [forecast(), post_release]), check_exact=True)
    pd.testing.assert_frame_equal(old, admit([actual(), revision], as_of="2024-03-14T14:00Z"), check_exact=True)
    assert admit(actual_rows=[revision], as_of="2024-03-14T14:00Z").empty


def test_exact_duplicates_are_idempotent_but_conflicting_initial_releases_reject():
    pd.testing.assert_frame_equal(admit(), admit([actual(), actual()], [forecast(), forecast()]), check_exact=True)
    with pytest.raises(ValueError, match="immutable initial"):
        admit([actual(), actual(value=99, version_id="other")])


def test_ambiguous_forecast_clocks_or_versions_reject():
    with pytest.raises(ValueError, match="versions"):
        admit(forecast_rows=[forecast(), forecast(value=4)])
    with pytest.raises(ValueError, match="instants"):
        admit(forecast_rows=[forecast(), forecast(value=4, version_id="other")])


def test_invalid_provenance_naive_clocks_and_inverted_clocks_reject():
    with pytest.raises(ValueError, match="SHA256"):
        admit(forecast_rows=[forecast(content_sha256="missing")])
    with pytest.raises(ValueError, match="timezone"):
        admit(forecast_rows=[forecast(published_at="2024-03-11T18:00:00")])
    with pytest.raises(ValueError, match="precede"):
        admit(forecast_rows=[forecast(available_at="2024-03-11T17:00Z")])
    with pytest.raises(ValueError, match="initial/revision"):
        admit(actual_rows=[actual(release_stage="latest")])


def test_caller_tables_are_not_mutated():
    a, f = pd.DataFrame([actual()]), pd.DataFrame([forecast()])
    before_a, before_f = a.copy(deep=True), f.copy(deep=True)
    admit_macro_surprises(a, f, as_of="2024-03-12T13:30Z", forecast_source_id="survey", forecast_statistic="median")
    pd.testing.assert_frame_equal(a, before_a, check_exact=True)
    pd.testing.assert_frame_equal(f, before_f, check_exact=True)


@pytest.mark.parametrize("statistic", ["", "unspecified", "single_analyst"])
def test_implicit_or_single_analyst_statistic_is_not_consensus(statistic):
    with pytest.raises(ValueError, match="statistic"):
        admit(forecast_statistic=statistic)


def test_unknown_forecast_statistic_and_missing_schema_reject():
    with pytest.raises(ValueError, match="statistic"):
        admit(forecast_rows=[forecast(forecast_statistic="unknown")])
    with pytest.raises(ValueError, match="schema"):
        admit_macro_surprises(pd.DataFrame(), pd.DataFrame(), as_of="2024-03-12T13:30Z",
                              forecast_source_id="survey", forecast_statistic="median")
