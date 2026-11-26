"""Native macro input timing and gaps; no mocked profitability claims."""
import hashlib

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.cboe_vix import cboe_vix_session_inputs, vix_inputs_at_open


def sessions(start="2024-03-07", end="2024-03-12"):
    return xcals.get_calendar("XNYS").sessions_in_range(start, end)


def body(rows=None):
    if rows is None:
        rows = ["03/07/2024,14,16,13,15", "03/08/2024,15,18,14,17",
                "03/11/2024,17,19,16,18", "03/12/2024,18,20,17,19"]
    return ("DATE,OPEN,HIGH,LOW,CLOSE\n" + "\n".join(rows) + "\n").encode()


def prepare(data=None, index=None):
    data = body() if data is None else data
    return cboe_vix_session_inputs(data, sessions() if index is None else index,
                                   source_sha256=hashlib.sha256(data).hexdigest())


def test_scalar_values_and_previous_cash_session_change():
    result = prepare()
    assert result["audit"]["known_sessions"] == 4
    assert result["audit"]["historical_feed_vintage_certified"] is False
    assert result["audit"]["tradable_instrument"] is False
    frame = result["data"]
    assert np.isnan(frame.vix_change1.iloc[0])
    assert frame.vix_change1.iloc[2] == pytest.approx(18 / 17 - 1)
    assert frame.attrs["source_sha256"] == hashlib.sha256(body()).hexdigest()


def test_next_open_uses_exact_friday_before_dst_monday():
    result = vix_inputs_at_open(prepare()["data"], sessions("2024-03-08", "2024-03-12"))
    row = result.loc["2024-03-11"]
    assert row.source_session == pd.Timestamp("2024-03-08")
    assert row.vix_close == 17  # Monday's 18 cannot be observed at Monday's open.
    assert row.available_at == pd.Timestamp("2024-03-08T22:15Z")
    assert row.execution_at == pd.Timestamp("2024-03-11T13:30Z")
    assert result.loc["2024-03-12", "available_at"] == pd.Timestamp("2024-03-11T21:15Z")


def test_holiday_row_is_preserved_in_audit_and_excluded_from_cash_grid():
    data = body(["07/03/2024,14,16,13,15", "07/04/2024,90,99,89,98",
                 "07/05/2024,15,18,14,17", "07/08/2024,17,19,16,18"])
    result = prepare(data, sessions("2024-07-03", "2024-07-08"))
    assert result["audit"]["excluded_non_xnys_rows_in_range"] == 1
    assert result["data"].loc["2024-07-05", "vix_previous_close"] == 15
    aligned = vix_inputs_at_open(result["data"], sessions("2024-07-05", "2024-07-08"))
    assert aligned.loc["2024-07-05", "source_session"] == pd.Timestamp("2024-07-03")
    assert aligned.loc["2024-07-05", "available_at"] == pd.Timestamp("2024-07-03T21:15Z")


@pytest.mark.parametrize("missing", [True, False])
def test_missing_or_invalid_prior_day_never_carries_stale_vix(missing):
    rows = ["03/07/2024,14,16,13,15", "03/11/2024,17,19,16,18",
            "03/12/2024,18,20,17,19"]
    if not missing:
        rows.insert(1, "03/08/2024,15,16,14,17")  # close above reported high
    result = prepare(body(rows))
    assert not result["data"].loc["2024-03-08", "observation_known"]
    assert np.isnan(result["data"].loc["2024-03-11", "vix_change1"])
    aligned = vix_inputs_at_open(result["data"], sessions("2024-03-11", "2024-03-12"))
    assert not aligned.loc["2024-03-11", "observation_known"]
    assert np.isnan(aligned.loc["2024-03-11", "vix_close"])


@pytest.mark.parametrize("value", ["0", "-1", "Infinity", "nan", "."])
def test_invalid_numeric_is_explicit_unknown(value):
    result = prepare(body([f"03/07/2024,{value},16,13,15"]), sessions("2024-03-07", "2024-03-07"))
    assert result["audit"]["invalid_selected_sessions"] == 1
    assert result["data"].reason.iloc[0] == "invalid_source_ohlc"


def test_future_mutations_and_truncation_cannot_change_past_open_inputs():
    early = sessions("2024-03-08", "2024-03-11")
    full = prepare()["data"]
    altered = prepare(body(["03/07/2024,14,16,13,15", "03/08/2024,15,18,14,17",
                            "03/11/2024,900,990,890,980", "03/12/2024,980,999,970,990"]))["data"]
    a = vix_inputs_at_open(full, early).drop(columns="source_sha256")
    b = vix_inputs_at_open(altered, early).drop(columns="source_sha256")
    # Different whole-source hashes are expected; observation values remain exact.
    a.attrs = {}; b.attrs = {}
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    short = prepare(body(["03/07/2024,14,16,13,15", "03/08/2024,15,18,14,17"]),
                    sessions("2024-03-07", "2024-03-08"))["data"]
    c = vix_inputs_at_open(short, early).drop(columns="source_sha256"); c.attrs = {}
    pd.testing.assert_frame_equal(a, c, check_exact=True)


def test_unavailable_previous_session_is_unknown_and_input_not_mutated():
    frame = prepare()["data"]; before = frame.copy(deep=True)
    aligned = vix_inputs_at_open(frame, sessions())
    assert not aligned.observation_known.iloc[0]
    assert aligned.reason.iloc[0] == "missing_preceding_session"
    pd.testing.assert_frame_equal(frame, before, check_exact=True)


@pytest.mark.parametrize("rows", [
    ["03/07/2024,14,16,13,15", "03/07/2024,14,16,13,15"],
    ["03/08/2024,15,18,14,17", "03/07/2024,14,16,13,15"],
    ["2024-03-07,14,16,13,15"],
])
def test_duplicate_unsorted_or_wrong_format_source_dates_reject(rows):
    with pytest.raises(ValueError):
        prepare(body(rows))


def test_wrong_schema_hash_and_compressed_calendar_reject():
    with pytest.raises(ValueError, match="SHA256"):
        cboe_vix_session_inputs(body(), sessions(), source_sha256="a" * 64)
    with pytest.raises(ValueError, match="schema"):
        prepare(body().replace(b"OPEN", b"open"))
    with pytest.raises(ValueError, match="Complete XNYS"):
        prepare(index=sessions().delete(1))
    with pytest.raises(ValueError, match="naive"):
        prepare(index=sessions().tz_localize("UTC"))


def test_naive_or_earlier_availability_override_rejects():
    frame = prepare()["data"]
    frame["available_at"] = frame.available_at.dt.tz_localize(None)
    with pytest.raises(ValueError, match="availability"):
        vix_inputs_at_open(frame, sessions())
    frame = prepare()["data"]
    frame["available_at"] -= pd.Timedelta(hours=2)
    with pytest.raises(ValueError, match="availability"):
        vix_inputs_at_open(frame, sessions())
