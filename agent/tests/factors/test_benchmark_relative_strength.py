"""Causal coverage and benchmark-input contracts for the local allocation feature."""

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError, SkipAlpha


def panel():
    index = pd.bdate_range("2020-01-01", periods=120)
    t = np.arange(len(index))[:, None]
    close = pd.DataFrame(np.exp(t * np.array([0.002, -0.001, 0.005])), index=index, columns=list("ABC"))
    benchmark = pd.DataFrame(np.tile(np.exp(t * 0.001), (1, 3)), index=index, columns=close.columns)
    return {"close": close, "benchmark_close": benchmark}


def test_registry_formula_and_prefix_causality():
    data = panel()
    reg = Registry()
    result = reg.compute("core_benchmark_relative_strength_30", data)
    assert result.iloc[:30].isna().all().all()
    np.testing.assert_allclose(result.iloc[30].to_numpy(), np.exp(30 * np.array([0.001, -0.002, 0.004])) - 1)
    truncated = reg.compute("core_benchmark_relative_strength_30", {k: v.iloc[:75] for k, v in data.items()})
    pd.testing.assert_frame_equal(truncated, result.iloc[:75])


def test_missing_interior_and_zero_benchmark_are_not_bridged():
    data = panel()
    data["close"].iloc[45, 0] = np.nan
    data["benchmark_close"].iloc[50, 1] = 0
    result = Registry().compute("core_benchmark_relative_strength_30", data)
    assert result.iloc[45:76, 0].isna().all()
    assert result.iloc[50:81, 1].isna().all()
    assert np.isfinite(result.iloc[76, 0]) and np.isfinite(result.iloc[81, 1])


def test_benchmark_required_and_axes_must_match():
    data = panel()
    with pytest.raises(SkipAlpha):
        Registry().compute("core_benchmark_relative_strength_30", {"close": data["close"]})
    data["benchmark_close"] = data["benchmark_close"].iloc[1:]
    with pytest.raises(RegistryError, match="identical"):
        Registry().compute("core_benchmark_relative_strength_30", data)
