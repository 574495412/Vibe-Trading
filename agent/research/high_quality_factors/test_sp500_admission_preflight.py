"""The admission preflight measures input coverage, not factor performance."""

import hashlib
import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.sp500_admission_preflight import audit_months


def _fixture():
    sessions = pd.bdate_range("2004-01-01", periods=280)
    pos = 260
    rows = []
    for ticker in ("A", "B"):
        for index in (pos, pos - 21, pos - 252, pos + 1):
            rows.append({"ticker": ticker, "date": sessions[index], "adj_close": 10.,
                         "open": 11., "source": "example"})
    prices = pd.DataFrame(rows)
    intervals = pd.DataFrame({"ticker": ["A", "B"], "start": [sessions[0]] * 2,
                              "end": [pd.NaT, pd.NaT]})
    flags = pd.DataFrame({"ticker": ["A"], "date": [sessions[pos + 1]],
                          "kind": ["publisher marked non-trade"]})
    return sessions, pos, intervals, prices, flags


def test_next_open_flags_do_not_change_signal_time_coverage():
    sessions, pos, intervals, prices, flags = _fixture()
    first = audit_months(sessions, [pos], intervals, prices, flags)
    totals = first["totals"]
    assert totals["three_price_endpoints_valid"] == 2
    assert totals["next_open_positive"] == 2
    assert totals["next_no_trade"] == 1
    assert totals["next_positive_and_not_vendor_flag"] == 1
    assert first["candidate_economic_quality"].startswith("UNKNOWN")
    assert first["execution"].startswith("NOT_ADMITTED")

    changed = prices.copy()
    changed.loc[changed.date == sessions[pos + 1], "open"] = None
    later = audit_months(sessions, [pos], intervals, changed, flags)
    assert later["totals"]["three_price_endpoints_valid"] == 2
    assert later["totals"]["signal_no_trade"] == totals["signal_no_trade"]
    assert later["totals"]["next_open_positive"] == 0


@pytest.mark.parametrize("column", ["open", "adj_close"])
@pytest.mark.parametrize("form", ["native", "nullable", "python", "numpy", "category"])
def test_boolean_prices_cannot_inflate_coverage(column, form):
    sessions, pos, intervals, prices, flags = _fixture()
    if form == "native":
        prices[column] = True
    elif form == "nullable":
        prices[column] = pd.Series(True, index=prices.index, dtype="boolean")
    elif form == "category":
        prices[column] = pd.Categorical([True] + [1.5] * (len(prices) - 1))
    else:
        prices[column] = prices[column].astype(object)
        prices.loc[prices.date == sessions[pos + 1], column] = (
            True if form == "python" else np.bool_(True)
        )
    with pytest.raises(ValueError, match="booleans"):
        audit_months(sessions, [pos], intervals, prices, flags)


@pytest.mark.parametrize("column", ["open", "adj_close"])
@pytest.mark.parametrize("form", ["native", "python", "numpy", "category"])
def test_complex_prices_cannot_inflate_coverage(column, form):
    sessions, pos, intervals, prices, flags = _fixture()
    if form == "native":
        prices[column] = prices[column].astype(complex) + 3j
    elif form == "category":
        prices[column] = pd.Categorical([1 + 3j] + [1.5] * (len(prices) - 1))
    else:
        prices[column] = prices[column].astype(object)
        prices.at[0, column] = 1 + 3j if form == "python" else np.complex128(1 + 3j)
    with pytest.raises(ValueError, match="complex"):
        audit_months(sessions, [pos], intervals, prices, flags)


def test_duplicate_prices_or_flags_fail_closed():
    sessions, pos, intervals, prices, flags = _fixture()
    with pytest.raises(ValueError, match="duplicate"):
        audit_months(sessions, [pos], intervals, pd.concat([prices, prices.iloc[[0]]]), flags)
    with pytest.raises(ValueError, match="duplicate"):
        audit_months(sessions, [pos], intervals, prices, pd.concat([flags, flags]))


def test_overlapping_membership_fails_closed():
    sessions, pos, intervals, prices, flags = _fixture()
    with pytest.raises(ValueError, match="overlapping"):
        audit_months(sessions, [pos], pd.concat([intervals, intervals.iloc[[0]]]), prices, flags)


def test_empty_membership_is_not_reported_as_valid_coverage():
    sessions, pos, intervals, prices, flags = _fixture()
    intervals["start"] = sessions[pos + 1]
    with pytest.raises(ValueError, match="empty"):
        audit_months(sessions, [pos], intervals, prices, flags)


def test_source_fingerprint_rejects_same_length_change(tmp_path, monkeypatch):
    from research.high_quality_factors import sp500_admission_preflight as preflight

    source = tmp_path / "sample.bin"
    source.write_bytes(b"one")
    monkeypatch.setattr(preflight, "EXPECTED", {"sample.bin": hashlib.sha256(b"one").hexdigest()})
    assert preflight.verify_inputs(tmp_path)["sample.bin"] == hashlib.sha256(b"one").hexdigest()
    source.write_bytes(b"two")
    with pytest.raises(ValueError, match="hash mismatch"):
        preflight.verify_inputs(tmp_path)
