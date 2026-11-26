import hashlib

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.pastor_stambaugh import read_liquidity_author_file, liquidity_window_admission


def source(tmp_path, *, change=None):
    months = pd.period_range("2019-01", "2025-12", freq="M")
    headers = [
        "% LIQUIDITY FACTORS OF PASTOR AND STAMBAUGH (JPE 2003) UPDATED THROUGH DEC 2025",
        "% Column 1: Month",
        "% Column 2: Levels of aggregated liquidity (Figure 1 in the paper)",
        "% Column 3: Innovations in aggregated liquidity (non-traded liquidity factor; equation(8); the main series)",
        "% Column 4: Traded liquidity factor (LIQ_V, 10-1 portfolio return)",
    ]
    rows = [f"{m.year}{m.month:02d} -.02 .003 -99" for m in months]
    if change:
        headers, rows = change(headers, rows)
    path = tmp_path / "liquidity.txt"
    path.write_text("\n".join(headers + rows))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return read_liquidity_author_file(path, expected_sha256=digest)


def test_raw_units_series_identity_and_missing_sentinel(tmp_path):
    parsed = source(tmp_path)
    assert parsed["monthly"].innovation.iloc[-1] == .003
    assert parsed["monthly"].aggregate_level.iloc[-1] == -.02
    assert parsed["monthly"].traded_return.isna().all()
    assert not parsed["historical_first_seen_certified"]


def test_exact_hash_rejects_changed_bytes(tmp_path):
    parsed = source(tmp_path)
    path = tmp_path / "liquidity.txt"
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="SHA256"):
        read_liquidity_author_file(path, expected_sha256=parsed["source_sha256"])


@pytest.mark.parametrize("change", [
    lambda h,r: (h, r[:5] + r[6:]),
    lambda h,r: (h, r[:5] + [r[4]] + r[5:]),
    lambda h,r: (h, r[:-1]),
    lambda h,r: (h, r[:-1] + [r[-1].replace(".003", "nan")]),
    lambda h,r: ([x.replace("Innovations in aggregated", "Levels of aggregated") for x in h], r),
])
def test_rejects_gaps_duplicates_update_mismatch_and_bad_values(tmp_path, change):
    with pytest.raises(ValueError):
        source(tmp_path, change=change)


def test_unknown_or_late_availability_never_becomes_known(tmp_path):
    parsed = source(tmp_path)
    kwargs = dict(decision_month="2025-12", asof="2026-01-31T21:00:00Z")
    unknown = liquidity_window_admission(parsed, **kwargs)
    assert unknown["reason"] == "unknown_historical_availability" and unknown["window"] is None
    late = liquidity_window_admission(parsed, **kwargs, available_at="2026-02-01T00:00:00Z")
    assert late["reason"] == "source_not_yet_available"
    known = liquidity_window_admission(parsed, **kwargs, available_at="2026-01-10T00:00:00Z")
    assert known["status"] == "KNOWN_INPUT_ONLY" and len(known["window"]) == 60


def test_missing_latest_month_never_carries_prior_value(tmp_path):
    parsed = source(tmp_path)
    state = liquidity_window_admission(parsed, decision_month="2026-01", asof="2026-01-31T21:00:00Z", available_at="2026-01-01T00:00:00Z")
    assert state["finite_innovations_in60_calendar_months"] == 59
    assert state["reason"] == "missing_exact_decision_month_innovation"
    assert state["window"] is None


def test_minimum36_and_no_missing_innovation_fill(tmp_path):
    parsed = source(tmp_path)
    parsed["monthly"].loc["2021-01":"2023-01", "innovation"] = np.nan
    state = liquidity_window_admission(parsed, decision_month="2025-12", asof="2026-01-31T21:00:00Z", available_at="2026-01-01T00:00:00Z")
    assert state["finite_innovations_in60_calendar_months"] == 35
    assert state["reason"] == "fewer_than36finite_innovations"
    parsed["monthly"].loc["2023-01", "innovation"] = 0
    assert liquidity_window_admission(parsed, decision_month="2025-12", asof="2026-01-31T21:00:00Z", available_at="2026-01-01T00:00:00Z")["status"] == "KNOWN_INPUT_ONLY"


def test_future_observation_perturbation_does_not_enter_window(tmp_path):
    parsed = source(tmp_path)
    kwargs = dict(decision_month="2024-06", asof="2024-07-31T20:00:00Z", available_at="2024-07-01T00:00:00Z")
    before = liquidity_window_admission(parsed, **kwargs)["window"]
    parsed["monthly"].loc["2024-07":, "innovation"] *= 1000
    pd.testing.assert_frame_equal(before, liquidity_window_admission(parsed, **kwargs)["window"], check_exact=True)


def test_unknown_clock_and_future_month_rejected(tmp_path):
    parsed = source(tmp_path)
    with pytest.raises(ValueError, match="timezone"):
        liquidity_window_admission(parsed, decision_month="2025-12", asof="2026-01-31")
    with pytest.raises(ValueError, match="follow"):
        liquidity_window_admission(parsed, decision_month="2026-03", asof="2026-01-31T21:00:00Z")
