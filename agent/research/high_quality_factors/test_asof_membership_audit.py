"""Independent eligibility audit on invented observations."""

import pandas as pd
import pytest

from research.high_quality_factors.asof_membership_audit import audit_asof_membership
from research.high_quality_factors.membership import membership_at_close


def fixture():
    idx = pd.date_range("2024-03-08 16:00", periods=3, freq="B", tz="America/New_York")
    members = pd.DataFrame({"A": [True, True, True], "B": [True, False, True],
                            "C": [True, True, pd.NA], "D": [True, True, True],
                            "E": [True, True, True]}, index=idx, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in members.columns}, index=idx)
    signal = idx[-1]
    members.at[signal, "B"] = False
    known.at[signal, "D"] = signal + pd.Timedelta(nanoseconds=1)
    known.at[signal, "E"] = pd.NaT
    view = membership_at_close(members, known)
    return members, known, signal, view


def test_complete_signal_universe_including_exclusions_is_reconstructed():
    membership, known, signal, view = fixture()
    receipt = audit_asof_membership(membership, known, [signal], view.eligible, view.reason)
    assert receipt["membership_conformance"] == "pass" and receipt["cells_checked"] == 5
    assert receipt["reason_counts"] == {"known_after_close": 1, "known_member": 1,
                                         "known_nonmember": 1, "missing_known_at": 1,
                                         "unknown_membership": 1}
    assert receipt["source_completeness"] == "unknown"


def test_wrongly_excluded_known_member_is_rejected_even_when_reason_is_altered():
    membership, known, signal, view = fixture()
    eligible, reasons = view.eligible.copy(), view.reason.copy()
    eligible.at[signal, "A"] = False
    reasons.at[signal, "A"] = "known_nonmember"
    with pytest.raises(ValueError, match="eligibility"):
        audit_asof_membership(membership, known, [signal], eligible, reasons)


@pytest.mark.parametrize("name,reason", [("B", "known_member"), ("C", "known_nonmember"),
                                          ("D", "known_nonmember"), ("E", "known_nonmember")])
def test_wrong_exclusion_reasons_are_not_silently_relabelled(name, reason):
    membership, known, signal, view = fixture()
    reasons = view.reason.copy()
    reasons.at[signal, name] = reason
    with pytest.raises(ValueError, match="reason"):
        audit_asof_membership(membership, known, [signal], view.eligible, reasons)


def test_exact_close_is_known_but_one_nanosecond_later_is_not():
    membership, known, signal, _ = fixture()
    known.at[signal, "A"] = signal
    known.at[signal, "D"] = signal + pd.Timedelta(nanoseconds=1)
    view = membership_at_close(membership, known)
    receipt = audit_asof_membership(membership, known, [signal], view.eligible, view.reason)
    assert receipt["membership_conformance"] == "pass"
    assert view.eligible.at[signal, "A"] and not view.eligible.at[signal, "D"]


def test_utc_and_shanghai_representations_of_same_instants_agree():
    membership, known, signal, _ = fixture()
    for timezone in ("UTC", "Asia/Shanghai"):
        source = membership.copy()
        source.index = source.index.tz_convert(timezone)
        times = known.copy()
        times.index = times.index.tz_convert(timezone)
        view = membership_at_close(source, times)
        receipt = audit_asof_membership(source, times, [signal.tz_convert(timezone)], view.eligible, view.reason)
        assert receipt["membership_conformance"] == "pass" and receipt["cells_checked"] == 5


def test_missing_member_does_not_infer_or_inspect_its_timestamp():
    membership, known, signal, _ = fixture()
    known = known.astype(object)
    known.at[signal, "C"] = "not-a-timestamp"
    view = membership_at_close(membership, known)
    assert audit_asof_membership(membership, known, [signal], view.eligible, view.reason)["membership_conformance"] == "pass"
    membership.at[signal, "C"] = True
    with pytest.raises(ValueError, match="timezone-aware"):
        audit_asof_membership(membership, known, [signal], view.eligible, view.reason)


def test_empty_signal_list_is_unknown():
    membership, known, _, view = fixture()
    receipt = audit_asof_membership(membership, known, [], view.eligible, view.reason)
    assert receipt["membership_conformance"] == "unknown" and receipt["cells_checked"] == 0
