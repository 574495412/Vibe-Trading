"""Synthetic version histories; these tests do not establish data provenance."""

import json

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.asof_momentum import momentum_252_21_asof
from research.high_quality_factors.momentum import momentum_252_21


def fixture():
    idx = pd.date_range("2020-01-01 16:00", periods=254, freq="B", tz="America/New_York")
    eligible = pd.DataFrame(True, index=idx, columns=["A", "B"], dtype="boolean")
    signal = idx[252]
    rows = []
    for name, recent in (("A", 110.), ("B", 120.)):
        for date, price in ((idx[0], 100.), (idx[231], recent), (signal, recent)):
            rows.append({"id": name, "price_date": date, "known_at": date,
                         "revision_id": "original", "state": "value", "adjusted_close": price})
    return idx, eligible, signal, pd.DataFrame(rows)


def append(versions, idx, known, *, state="value", price=80., revision="revision", name="A"):
    return pd.concat([versions, pd.DataFrame([{"id": name, "price_date": idx[0], "known_at": known,
                                               "revision_id": revision, "state": state,
                                               "adjusted_close": price}])], ignore_index=True)


def selected(result, name="A", role="old"):
    rows = result.observations
    return rows[(rows.id == name) & (rows.role == role)].iloc[0]


def test_later_revision_of_old_price_cannot_change_historical_signal():
    idx, eligible, signal, versions = fixture()
    original = momentum_252_21_asof(versions, idx, eligible, [signal])
    later = append(versions, idx, signal + pd.Timedelta(seconds=1))
    after = momentum_252_21_asof(later, idx, eligible, [signal])
    pd.testing.assert_frame_equal(original.scores, after.scores)
    assert original.scores.loc[signal].idxmax() == "B"
    assert selected(after).revision_id == "original"
    earlier = append(versions, idx, signal - pd.Timedelta(seconds=1))
    changed = momentum_252_21_asof(earlier, idx, eligible, [signal])
    assert changed.scores.loc[signal].idxmax() == "A"
    assert selected(changed).revision_id == "revision"
    assert selected(changed).known_at == signal - pd.Timedelta(seconds=1)


@pytest.mark.parametrize("state", ["missing", "withdrawn"])
def test_latest_missing_or_withdrawal_cannot_fall_back_to_older_value(state):
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal, state=state, price=np.nan)
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert pd.isna(result.scores.at[signal, "A"])
    assert result.reasons.at[signal, "A"] == f"old:{state}"
    assert selected(result).reason == state and selected(result).revision_id == "revision"
    assert result.reasons.at[signal, "B"] == "undefined_cross_section"


def test_same_time_conflict_is_unknown_until_later_unique_revision():
    idx, eligible, signal, versions = fixture()
    when = signal - pd.Timedelta(seconds=2)
    versions = append(versions, idx, when, revision="r1")
    versions = append(versions, idx, when, revision="r2", price=81.)
    conflict = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(conflict).reason == "latest_timestamp_conflict"
    assert selected(conflict).revision_id is None
    assert json.loads(selected(conflict).conflict_revision_ids_json) == ["r1", "r2"]
    assert pd.isna(conflict.scores.at[signal, "A"])
    versions = append(versions, idx, signal - pd.Timedelta(seconds=1), revision="r3")
    resolved = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(resolved).revision_id == "r3" and resolved.scores.loc[signal].idxmax() == "A"


def test_future_conflicts_do_not_contaminate_prior_selection():
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal + pd.Timedelta(seconds=1), revision="r1")
    versions = append(versions, idx, signal + pd.Timedelta(seconds=1), revision="r2")
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(result).revision_id == "original"
    assert result.scores.loc[signal].idxmax() == "B"


def test_same_price_date_uses_signal_specific_versions():
    old_idx, _, _, versions = fixture()
    idx = pd.date_range(old_idx[0], periods=274, freq="B")
    eligible = pd.DataFrame(True, index=idx, columns=["A", "B"], dtype="boolean")
    first, second = idx[252], idx[273]
    extra = []
    for name, now in (("A", 200.), ("B", 120.)):
        for date, price in ((idx[21], 100.), (second, now)):
            extra.append({"id": name, "price_date": date, "known_at": date,
                          "revision_id": "original", "state": "value", "adjusted_close": price})
    extra.append({"id": "A", "price_date": first, "known_at": idx[253],
                  "revision_id": "later", "state": "value", "adjusted_close": 200.})
    versions = pd.concat([versions, pd.DataFrame(extra)], ignore_index=True)
    result = momentum_252_21_asof(versions, idx, eligible, [first, second])
    trace = result.observations
    first_current = trace[(trace.signal_date == first) & (trace.id == "A") & (trace.role == "current")].iloc[0]
    second_recent = trace[(trace.signal_date == second) & (trace.id == "A") & (trace.role == "recent")].iloc[0]
    assert first_current.price_date == second_recent.price_date == first
    assert first_current.revision_id == "original" and first_current.value == 110.
    assert second_recent.revision_id == "later" and second_recent.value == 200.
    assert result.scores.loc[first].idxmax() == "B" and result.scores.loc[second].idxmax() == "A"


def test_conflict_at_same_instant_remains_conflict_across_timezone_notation():
    idx, eligible, signal, versions = fixture()
    when = signal - pd.Timedelta(seconds=2)
    versions = append(versions, idx, when, revision="r1")
    versions = append(versions, idx, when.tz_convert("UTC"), revision="r2")
    versions["known_at"] = pd.to_datetime(versions.known_at, utc=True)
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert selected(result).reason == "latest_timestamp_conflict"
    assert json.loads(selected(result).conflict_revision_ids_json) == ["r1", "r2"]


def test_trace_conflict_is_parquet_serializable_and_empty_signals_keep_timezone(tmp_path):
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal, revision="r1")
    versions = append(versions, idx, signal, revision="r2")
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    path = tmp_path / "observations.parquet"
    result.observations.to_parquet(path)
    restored = pd.read_parquet(path)
    restored_conflict = restored[(restored.id == "A") & (restored.role == "old")].iloc[0]
    assert json.loads(restored_conflict.conflict_revision_ids_json) == ["r1", "r2"]
    empty = momentum_252_21_asof(versions, idx, eligible, [])
    assert empty.scores.empty and empty.scores.index.tz == idx.tz


def test_late_current_price_unknown_and_membership_mask_are_separate():
    idx, eligible, signal, versions = fixture()
    mask = (versions.id == "A") & (versions.price_date == signal)
    versions.loc[mask, "known_at"] = signal + pd.Timedelta(nanoseconds=1)
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert result.reasons.at[signal, "A"] == "current:no_known_version"
    eligible.at[signal, "A"] = False
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert result.reasons.at[signal, "A"] == "ineligible"
    assert selected(result, role="current").reason == "no_known_version"


def test_static_complete_history_matches_frozen_formula():
    idx = pd.date_range("2020-01-01 16:00", periods=260, freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    prices = pd.DataFrame({"A": 100 * np.exp(.0001*t), "B": 100 * np.exp(.0002*t),
                           "C": 100 * np.exp(.0003*t)}, index=idx)
    eligible = pd.DataFrame(True, index=idx, columns=prices.columns, dtype="boolean")
    rows = [{"id": name, "price_date": date, "known_at": date, "revision_id": "v1",
             "state": "value", "adjusted_close": prices.at[date, name]}
            for date in idx for name in prices.columns]
    signals = [idx[252], idx[255], idx[259]]
    observed = momentum_252_21_asof(pd.DataFrame(rows), idx, eligible, signals)
    expected = momentum_252_21(prices, eligible=eligible).loc[signals]
    pd.testing.assert_frame_equal(observed.scores, expected, check_freq=False)
    assert observed.reasons.eq("ok").all().all()


def test_invalid_time_state_and_implicit_availability_are_rejected():
    idx, eligible, signal, versions = fixture()
    bad = versions.copy()
    bad.loc[0, "known_at"] = bad.loc[0, "price_date"] - pd.Timedelta(nanoseconds=1)
    with pytest.raises(ValueError, match="before its close"):
        momentum_252_21_asof(bad, idx, eligible, [signal])
    bad = versions.copy()
    bad["known_at"] = bad.known_at.dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone-aware"):
        momentum_252_21_asof(bad, idx, eligible, [signal])
    bad = versions.copy()
    bad.loc[0, "state"] = "withdrawn"
    with pytest.raises(ValueError, match="must not carry a price"):
        momentum_252_21_asof(bad, idx, eligible, [signal])


def test_invalid_latest_value_is_recorded_without_backfill():
    idx, eligible, signal, versions = fixture()
    versions = append(versions, idx, signal, price=0.)
    result = momentum_252_21_asof(versions, idx, eligible, [signal])
    assert result.reasons.at[signal, "A"] == "old:invalid_price"
    assert selected(result).revision_id == "revision"
