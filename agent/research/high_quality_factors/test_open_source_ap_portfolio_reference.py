from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from research.high_quality_factors import open_source_ap_portfolio_reference as ref


def fixture_frames():
    day = pd.Timestamp("2023-01-31")
    long = pd.DataFrame({"signalname": ["Mom12m"] * 3, "port": ["01", "10", "LS"],
                         "date": [day] * 3, "ret": [-1.0, 2.0, 3.0]})
    wide = pd.DataFrame({"date": [day], "Mom12m": [3.0]})
    return long, wide


def test_spread_and_wide_are_verified_in_percentage_points():
    long, wide = fixture_frames()
    r = ref.evaluate(long, wide, ["2023-01"])
    assert r["status"] == "PASS"
    assert r["months"][0]["spread_difference_pp"] == 0
    assert r["months"][0]["wide_difference_pp"] == 0
    assert r["years"]["2023"]["LS"]["annualized_arithmetic_percent"] == 36


def test_mismatch_is_failed_not_repaired():
    long, wide = fixture_frames()
    wide.loc[0, "Mom12m"] = 3.01
    r = ref.evaluate(long, wide, ["2023-01"])
    assert r["status"] == "FAIL"
    assert r["months"][0]["returns_percent"]["wide"] == 3.01


def test_absent_and_null_are_unknown_not_zero():
    long, wide = fixture_frames()
    long.loc[long["port"] == "01", "ret"] = None
    r = ref.evaluate(long, wide, ["2023-01", "2023-02"])
    assert r["status"] == "UNKNOWN"
    assert r["months"][0]["missing"] == ["01"]
    assert r["months"][1]["missing"] == ["01", "10", "LS", "wide"]
    assert r["years"]["2023"]["01"]["observed"] == 0
    assert r["years"]["2023"]["01"]["annualized_arithmetic_percent"] is None


def test_mismatched_date_fails_and_duplicate_month_rejected():
    long, wide = fixture_frames()
    wide.loc[0, "date"] = pd.Timestamp("2023-01-30")
    assert ref.evaluate(long, wide, ["2023-01"])["status"] == "FAIL"
    long = pd.concat([long, long.iloc[[0]]])
    with pytest.raises(ValueError, match="duplicate"):
        ref.evaluate(long, wide, ["2023-01"])


def test_nonfinite_nonnull_arrow_rejected_and_null_preserved(tmp_path: Path):
    path = tmp_path / "sample.parquet"
    pq.write_table(pa.table({"Mom12m": pa.array([float("nan")], type=pa.float64())}), path)
    with pytest.raises(ValueError, match="non-finite"):
        ref.read_parquet(path, ["Mom12m"])
    pq.write_table(pa.table({"Mom12m": pa.array([None], type=pa.float64())}), path)
    assert pd.isna(ref.read_parquet(path, ["Mom12m"]).iloc[0, 0])


def test_input_tampering_fails_before_parsing(tmp_path: Path):
    (tmp_path / "PredictorPortsFull.parquet").write_bytes(b"modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        ref.verify_inputs(tmp_path)
