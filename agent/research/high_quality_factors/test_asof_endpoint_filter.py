"""Non-endpoint optimization must not weaken full-input validation."""

import pandas as pd
import pytest

from research.high_quality_factors.asof_momentum import momentum_252_21_asof
from research.high_quality_factors.asof_signal_audit import audit_asof_signals
from research.high_quality_factors.test_asof_momentum import append, fixture, selected


def add_unrelated(versions, idx, **changes):
    row = {"id": "A", "price_date": idx[1], "known_at": idx[1], "revision_id": "unrelated",
           "state": "value", "adjusted_close": 101.}
    row.update(changes)
    return pd.concat([versions, pd.DataFrame([row])], ignore_index=True)


def audit(versions, idx, eligible, signal, result):
    return audit_asof_signals(versions, idx, eligible, [signal], result.scores,
                              result.reasons, result.observations)


def test_unrelated_valid_and_conflicting_revisions_do_not_change_required_endpoints():
    idx, eligible, signal, versions = fixture()
    expected = momentum_252_21_asof(versions, idx, eligible, [signal])
    extra = add_unrelated(versions, idx)
    extra = add_unrelated(extra, idx, revision_id="unrelated_conflict", adjusted_close=99.)
    actual = momentum_252_21_asof(extra, idx, eligible, [signal])
    pd.testing.assert_frame_equal(actual.scores, expected.scores)
    pd.testing.assert_frame_equal(actual.reasons, expected.reasons)
    pd.testing.assert_frame_equal(actual.observations, expected.observations)
    assert audit(extra, idx, eligible, signal, actual)["signal_conformance"] == "pass"


@pytest.mark.parametrize("changes", [
    {"state": "unsupported"},
    {"id": "unknown_security"},
    {"revision_id": ""},
    {"state": "withdrawn", "adjusted_close": 100.},
])
def test_unrelated_malformed_records_are_rejected_globally(changes):
    idx, eligible, signal, versions = fixture()
    expected = momentum_252_21_asof(versions, idx, eligible, [signal])
    malformed = add_unrelated(versions, idx, **changes)
    with pytest.raises(ValueError):
        momentum_252_21_asof(malformed, idx, eligible, [signal])
    with pytest.raises(ValueError):
        audit(malformed, idx, eligible, signal, expected)


def test_unrelated_version_known_before_its_price_close_is_rejected_globally():
    idx, eligible, signal, versions = fixture()
    expected = momentum_252_21_asof(versions, idx, eligible, [signal])
    malformed = add_unrelated(versions, idx, known_at=idx[1] - pd.Timedelta(nanoseconds=1))
    with pytest.raises(ValueError):
        momentum_252_21_asof(malformed, idx, eligible, [signal])
    with pytest.raises(ValueError):
        audit(malformed, idx, eligible, signal, expected)


def test_selected_future_conflict_and_withdrawal_keep_per_signal_cutoffs():
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal + pd.Timedelta(seconds=1), revision="future1")
    versions = append(versions, idx, signal + pd.Timedelta(seconds=1), revision="future2")
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(result).revision_id == "original"
    assert audit(versions, idx, eligible, signal, result)["signal_conformance"] == "pass"
    versions = append(versions, idx, signal, state="withdrawn", price=float("nan"), revision="withdrawal")
    withdrawn = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(withdrawn).reason == "withdrawn" and selected(withdrawn).revision_id == "withdrawal"
    assert audit(versions, idx, eligible, signal, withdrawn)["signal_conformance"] == "unknown"
