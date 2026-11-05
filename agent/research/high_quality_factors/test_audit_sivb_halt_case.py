"""Checks for the non-economic, single-halt data-quality audit."""

import hashlib

import pandas as pd
import pytest

from research.high_quality_factors import audit_sivb_halt_case as case


def inputs():
    prices = pd.DataFrame({
        "ticker": ["SIVB"] * 4,
        "date": pd.to_datetime(case.DATES),
        "open": [3., 3., 3., 3.], "close": [3., 3., 3., 3.],
        "volume": [10., 10., 10., 10.], "source": ["test"] * 4,
    })
    flags = pd.DataFrame({"ticker": pd.Series([], dtype="object"),
                          "date": pd.Series([], dtype="datetime64[ns]")})
    intervals = pd.DataFrame({"ticker": ["SIVB"], "start": pd.to_datetime(["2018-03-19"]),
                              "end": pd.to_datetime(["2023-03-15"])})
    return prices, flags, intervals


def test_positive_open_is_not_a_tradability_claim():
    result = case.examine(*inputs())
    assert result["external_evidence"]["halt_time_precedes_open"]
    assert result["finding"]["positive_open_in_package_on_halt_date"]
    assert result["finding"]["vendor_no_trade_flag_on_halt_date"] is False
    assert result["finding"]["execution_status"].startswith("UNKNOWN")
    assert all(row["source_membership_interval_active"] for row in result["dataset_rows"])


def test_flag_and_sign_are_measured_without_inference():
    prices, flags, intervals = inputs()
    flags = pd.DataFrame({"ticker": ["SIVB"], "date": [pd.Timestamp("2023-03-10")]})
    prices.loc[1, "open"] = 0.
    result = case.examine(prices, flags, intervals)
    assert result["finding"]["vendor_no_trade_flag_on_halt_date"]
    assert not result["finding"]["positive_open_in_package_on_halt_date"]


def test_missing_or_duplicate_rows_fail_closed():
    prices, flags, intervals = inputs()
    with pytest.raises(ValueError, match="rows is missing"):
        case.examine(prices.iloc[:-1], flags, intervals)
    with pytest.raises(ValueError, match="duplicated"):
        case.examine(pd.concat([prices, prices.iloc[[0]]]), flags, intervals)
    with pytest.raises(ValueError, match="interval"):
        case.examine(prices, flags, pd.concat([intervals, intervals]))


def test_hash_mismatch_rejected_before_case_analysis(tmp_path, monkeypatch):
    payload = tmp_path / "asset"
    payload.write_bytes(b"original")
    monkeypatch.setattr(case, "EXPECTED", {"asset": hashlib.sha256(b"original").hexdigest()})
    assert case.verify_sources(tmp_path)["asset"] == hashlib.sha256(b"original").hexdigest()
    payload.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="hash mismatch"):
        case.verify_sources(tmp_path)
