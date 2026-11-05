"""Exercise the research adapter through the project's actual registry."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.momentum import momentum_252_21
from src.factors.registry import Registry, RegistryError, SkipAlpha


ALPHA = "research_momentum_252_21"
ZOO_ROOT = Path(__file__).parent / "registry_zoo"


@pytest.fixture
def panel():
    dates = pd.date_range("2020-01-02 21:00", periods=360, freq="B", tz="UTC")
    t = np.arange(len(dates))
    close = pd.DataFrame({"A": 100.0 * np.exp(t * 0.001),
                          "B": 100.0 * np.exp(t * 0.0005),
                          "C": 100.0 * np.exp(t * 0.0001)}, index=dates)
    membership = pd.DataFrame(True, index=dates, columns=close.columns)
    known = pd.DataFrame({c: dates for c in close.columns}, index=dates)
    membership.loc[dates[-1], "C"] = False
    known.loc[dates[-2], "A"] = dates[-2] + pd.Timedelta(seconds=1)
    return {"close": close, "pit_membership": membership,
            "pit_membership_known_at": known}


def test_project_registry_loads_external_factor_and_matches_frozen_calculation(panel):
    registry = Registry(zoo_root=ZOO_ROOT)
    assert registry.health()["failed"] == 0
    assert registry.list(zoo="research") == [ALPHA]
    before = {name: value.copy(deep=True) for name, value in panel.items()}
    actual = registry.compute(ALPHA, panel)
    eligible = membership_at_close(panel["pit_membership"], panel["pit_membership_known_at"]).eligible
    expected = momentum_252_21(panel["close"], eligible=eligible)
    pd.testing.assert_frame_equal(actual, expected)
    assert pd.isna(actual.iloc[-1]["C"])
    assert pd.isna(actual.iloc[-2]["A"])
    for name in panel:
        pd.testing.assert_frame_equal(panel[name], before[name])


def test_registry_requires_membership_and_availability_timestamps(panel):
    registry = Registry(zoo_root=ZOO_ROOT)
    del panel["pit_membership_known_at"]
    with pytest.raises(SkipAlpha, match="pit_membership_known_at"):
        registry.compute(ALPHA, panel)


def test_registry_refuses_nonboolean_membership_and_naive_known_time(panel):
    registry = Registry(zoo_root=ZOO_ROOT)
    panel["pit_membership"] = panel["pit_membership"].astype(object)
    with pytest.raises(RegistryError, match="boolean dtype"):
        registry.compute(ALPHA, panel)
    panel["pit_membership"] = panel["pit_membership"].astype(bool)
    panel["pit_membership_known_at"]["A"] = panel["pit_membership_known_at"]["A"].dt.tz_localize(None)
    with pytest.raises(RegistryError, match="timezone-aware"):
        registry.compute(ALPHA, panel)


@pytest.mark.parametrize("state", [False, pd.NA])
def test_no_known_membership_produces_registry_error_not_a_flat_signal(panel, state):
    registry = Registry(zoo_root=ZOO_ROOT)
    panel["pit_membership"] = pd.DataFrame(
        state, index=panel["close"].index, columns=panel["close"].columns, dtype="boolean"
    )
    with pytest.raises(RegistryError, match=">95% NaN"):
        registry.compute(ALPHA, panel)


def test_future_input_changes_do_not_change_prior_registered_factor_values(panel):
    registry = Registry(zoo_root=ZOO_ROOT)
    original = registry.compute(ALPHA, panel)
    changed = {key: value.copy(deep=True) for key, value in panel.items()}
    cut = 300
    changed["close"].iloc[cut + 1 :, :] *= 3.0
    changed["pit_membership"].iloc[cut + 1 :, :] = False
    changed["pit_membership_known_at"].iloc[cut + 1 :, :] += pd.Timedelta(days=5)
    later = registry.compute(ALPHA, changed)
    pd.testing.assert_frame_equal(original.iloc[: cut + 1], later.iloc[: cut + 1])


def test_external_factor_is_not_installed_in_the_default_registry():
    assert ALPHA not in Registry().list()
