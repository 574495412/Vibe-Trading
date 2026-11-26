"""Independent-library parity, formation clocks and causal directional inputs."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError

REFERENCE = json.loads((Path(__file__).parents[1] / "data/directional14_talib_reference.json").read_text())
FACTOR = "core_equity_directional_balance_14"


def panel(case):
    index = pd.bdate_range("2020-01-01", periods=len(case["close"]))
    return {k: pd.DataFrame({"A": case[k]}, index=index, dtype=float) for k in ["high", "low", "close"]}


@pytest.mark.parametrize("case", REFERENCE["cases"], ids=lambda c: c["name"])
def test_matches_talib_signed_difference_including_flat_and_tiny_quotes(case):
    result = Registry().compute(FACTOR, panel(case))
    np.testing.assert_allclose(result.A, np.array(case["directional_balance14"], float), atol=1e-11, rtol=0, equal_nan=True)
    assert result.iloc[:14].isna().all().all() and result.iloc[14:].notna().all().all()
    assert result.iloc[14:].abs().le(100 + 1e-10).all().all()
    assert REFERENCE["unstable_periods"] == {"PLUS_DI": 0, "MINUS_DI": 0}
    assert Registry().get(FACTOR).meta["stage"] == "research"


def test_gap_restarts15_observations_without_stale_fill():
    data = panel(REFERENCE["cases"][0])
    for frame in data.values():
        frame.iloc[40] = np.nan
    result = Registry().compute(FACTOR, data)
    assert result.iloc[40:55].isna().all().all() and np.isfinite(result.iloc[55, 0])
    np.testing.assert_allclose(result.A, np.array(REFERENCE["gap_reference"]["directional_balance14"], float), atol=1e-11, rtol=0, equal_nan=True)
    pd.testing.assert_frame_equal(Registry().compute(FACTOR, {k: v.iloc[41:] for k, v in data.items()}), result.iloc[41:])


def test_prefix_future_perturbation_and_constant_share_unit_invariance():
    data = panel(REFERENCE["cases"][0])
    registry = Registry()
    expected = registry.compute(FACTOR, data)
    pd.testing.assert_frame_equal(registry.compute(FACTOR, {k: v.iloc[:70] for k, v in data.items()}), expected.iloc[:70])
    np.testing.assert_allclose(registry.compute(FACTOR, {k: v/10 for k, v in data.items()}), expected, atol=1e-11, rtol=0, equal_nan=True)
    for frame in data.values():
        frame.iloc[70:] *= 10
    pd.testing.assert_frame_equal(registry.compute(FACTOR, data).iloc[:70], expected.iloc[:70])


@pytest.mark.parametrize("change", ["misaligned", "unsorted", "inconsistent"])
def test_bad_data_contract_rejected(change):
    data = panel(REFERENCE["cases"][0])
    if change == "misaligned":
        data["high"] = data["high"].iloc[1:]
    elif change == "unsorted":
        data = {k: v.iloc[::-1] for k, v in data.items()}
    else:
        data["high"].iloc[30] = data["low"].iloc[30] - 1
    with pytest.raises(RegistryError):
        Registry().compute(FACTOR, data)
