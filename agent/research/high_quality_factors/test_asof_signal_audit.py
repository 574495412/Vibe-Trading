"""Independent as-of signal audit; all input rows are invented fixtures."""
import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.asof_momentum import momentum_252_21_asof
from research.high_quality_factors.asof_signal_audit import audit_asof_signals
from research.high_quality_factors.test_asof_momentum import fixture, append


def audit(versions, idx, eligible, signals, output):
    return audit_asof_signals(versions, idx, eligible, signals,
                              output.scores, output.reasons, output.observations)


def test_reconstructs_versions_and_refuses_forged_trace_and_score():
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal + pd.Timedelta(seconds=1), revision="future")
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    receipt = audit(versions, idx, eligible, [signal], result)
    assert receipt["signal_conformance"] == "pass"
    assert receipt["trace_conformance"] == "pass" and receipt["effective_signal_dates"] == 1
    assert receipt["trace_rows_checked"] == 6
    assert receipt["source_completeness"] == "unknown"
    bad = result.observations.copy()
    mask = (bad.id == "A") & (bad.role == "old")
    bad.loc[mask, "revision_id"] = "future"
    with pytest.raises(ValueError, match="revision_id"):
        audit_asof_signals(versions, idx, eligible, [signal], result.scores, result.reasons, bad)
    bad_score = result.scores.copy()
    bad_score.at[signal, "A"] *= -1
    with pytest.raises(ValueError, match="score"):
        audit_asof_signals(versions, idx, eligible, [signal], bad_score, result.reasons, result.observations)
    textual_score = result.scores.astype(object)
    textual_score.at[signal, "A"] = str(result.scores.at[signal, "A"])
    with pytest.raises(ValueError, match="score"):
        audit_asof_signals(versions, idx, eligible, [signal], textual_score, result.reasons, result.observations)
    with pytest.raises(ValueError, match="missing or extra"):
        audit_asof_signals(versions, idx, eligible, [signal], result.scores, result.reasons,
                           result.observations.iloc[:-1])


@pytest.mark.parametrize("state", ["withdrawn", "missing"])
def test_audit_refuses_backfill_after_withdrawal(state):
    idx, eligible, signal, versions = fixture()
    original = momentum_252_21_asof(versions, idx, eligible, [signal])
    versions = append(versions, idx, signal, state=state, price=np.nan)
    current = momentum_252_21_asof(versions, idx, eligible, [signal])
    receipt = audit(versions, idx, eligible, [signal], current)
    assert receipt["trace_conformance"] == "pass" and receipt["signal_conformance"] == "unknown"
    assert receipt["effective_signal_dates"] == 0
    with pytest.raises(ValueError, match="known_at|revision_id|value|reason"):
        audit(versions, idx, eligible, [signal], original)


def test_audit_retains_same_time_conflicts_until_newer_unique_revision():
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal - pd.Timedelta(seconds=2), revision="r1")
    versions = append(versions, idx, signal - pd.Timedelta(seconds=2), revision="r2")
    conflict = momentum_252_21_asof(versions, idx, eligible, [signal])
    receipt = audit(versions, idx, eligible, [signal], conflict)
    assert receipt["trace_conformance"] == "pass" and receipt["signal_conformance"] == "unknown"
    forged = conflict.observations.copy()
    forged.loc[(forged.id == "A") & (forged.role == "old"), "conflict_revision_ids_json"] = '["r1"]'
    with pytest.raises(ValueError, match="conflict_revision_ids_json"):
        audit_asof_signals(versions, idx, eligible, [signal], conflict.scores, conflict.reasons, forged)
    resolved_versions = append(versions, idx, signal - pd.Timedelta(seconds=1), revision="r3")
    resolved = momentum_252_21_asof(resolved_versions, idx, eligible, [signal])
    assert audit(resolved_versions, idx, eligible, [signal], resolved)["signal_conformance"] == "pass"


def test_eligibility_and_empty_signal_are_not_admission():
    idx, eligible, signal, versions = fixture()
    eligible.at[signal, "A"] = False
    output = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert output.reasons.at[signal, "A"] == "ineligible"
    assert audit(versions, idx, eligible, [signal], output)["source_completeness"] == "unknown"
    forged = output.reasons.copy()
    forged.at[signal, "A"] = "ok"
    with pytest.raises(ValueError, match="signal reason"):
        audit_asof_signals(versions, idx, eligible, [signal], output.scores, forged, output.observations)
    empty = momentum_252_21_asof(versions, idx, eligible, [])
    receipt = audit(versions, idx, eligible, [], empty)
    assert receipt["signal_conformance"] == "unknown" and receipt["trace_conformance"] == "unknown"
    assert receipt["effective_signal_dates"] == 0


def test_matching_missing_versions_are_audited_but_not_an_effective_signal():
    idx, eligible, signal, versions = fixture()
    versions = versions.iloc[:0].copy()
    output = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert output.scores.isna().all().all()
    receipt = audit(versions, idx, eligible, [signal], output)
    assert receipt["trace_conformance"] == "pass"
    assert receipt["signal_conformance"] == "unknown"
    assert receipt["effective_signal_dates"] == 0 and receipt["trace_rows_checked"] == 6


def test_distinct_raw_returns_can_round_to_tied_scores_but_remain_unknown():
    idx = pd.date_range("2020-01-01 16:00", periods=253, freq="B", tz="UTC")
    signal = idx[-1]
    names = ["A", "B", "C"]
    eligible = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    recent = {"A": 1., "B": 1.0000000000000002, "C": 1e16}
    versions = pd.DataFrame([
        {"id": name, "price_date": date, "known_at": date, "revision_id": "v1",
         "state": "value", "adjusted_close": value}
        for name in names for date, value in ((idx[0], 1.), (idx[231], recent[name]), (signal, 1.))
    ])
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert result.scores.at[signal, "A"] == result.scores.at[signal, "B"]
    receipt = audit(versions, idx, eligible, [signal], result)
    assert receipt["signal_conformance"] == "unknown" and receipt["distinct_raw_tie_pairs"] == 1
    # Each altered score remains inside the numeric tolerance, but reversing
    # the true ordering is not a permissible floating-point tie.
    forged = result.scores.copy()
    forged.at[signal, "A"] += 1e-11
    forged.at[signal, "B"] -= 1e-11
    with pytest.raises(ValueError, match="score order"):
        audit_asof_signals(versions, idx, eligible, [signal], forged, result.reasons, result.observations)


def test_equal_raw_values_are_valid_ties_but_tampered_ties_are_unknown():
    idx = pd.date_range("2020-01-01 16:00", periods=253, freq="B", tz="UTC")
    signal = idx[-1]
    names = ["A", "B", "C"]
    eligible = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    def make_values(b):
        recent = {"A": 1., "B": b, "C": 1e8}
        return pd.DataFrame([
            {"id": name, "price_date": date, "known_at": date, "revision_id": "v1",
             "state": "value", "adjusted_close": value}
            for name in names for date, value in ((idx[0], 1.), (idx[231], recent[name]), (signal, 1.))
        ])
    equal = make_values(1.)
    output = momentum_252_21_asof(equal, idx, eligible, [signal])
    assert output.scores.at[signal, "A"] == output.scores.at[signal, "B"]
    assert audit(equal, idx, eligible, [signal], output)["signal_conformance"] == "pass"

    distinct = make_values(1.0001)
    output = momentum_252_21_asof(distinct, idx, eligible, [signal])
    assert output.scores.at[signal, "A"] != output.scores.at[signal, "B"]
    forged = output.scores.copy()
    forged.at[signal, "B"] = forged.at[signal, "A"]
    receipt = audit_asof_signals(distinct, idx, eligible, [signal], forged, output.reasons, output.observations)
    assert receipt["signal_conformance"] == "unknown" and receipt["distinct_raw_tie_pairs"] == 1


def test_shared_observation_uses_three_different_signal_time_versions():
    idx = pd.date_range("2019-01-01 16:00", periods=505, freq="B", tz="UTC")
    names = ["A", "B"]
    eligible = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    rows = [{"id": name, "price_date": date, "known_at": date, "revision_id": "v0",
             "state": "value", "adjusted_close": 100. + i * (.1 if name == "A" else .2)}
            for i, date in enumerate(idx) for name in names]
    rows.extend({"id": "A", "price_date": idx[252], "known_at": known,
                 "revision_id": label, "state": "value", "adjusted_close": value}
                for known, label, value in ((idx[253], "v1", 150.), (idx[274], "v2", 130.)))
    versions = pd.DataFrame(rows)
    signals = [idx[252], idx[273], idx[504]]
    output = momentum_252_21_asof(versions, idx, eligible, signals)
    assert audit(versions, idx, eligible, signals, output)["trace_rows_checked"] == 18
    trace = output.observations
    for signal, role, revision in zip(signals, ("current", "recent", "old"), ("v0", "v1", "v2")):
        selected = trace[(trace.signal_date == signal) & (trace.id == "A") & (trace.role == role)].iloc[0]
        assert selected.price_date == idx[252] and selected.revision_id == revision
    forged = trace.copy()
    forged.loc[(forged.signal_date == signals[0]) & (forged.id == "A")
               & (forged.role == "current"), "revision_id"] = "v2"
    with pytest.raises(ValueError, match="revision_id"):
        audit_asof_signals(versions, idx, eligible, signals, output.scores, output.reasons, forged)
