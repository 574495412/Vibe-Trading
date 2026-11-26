"""Reference-library parity, corporate basis invariance and missing-session clocks."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError

REFERENCE = json.loads((Path(__file__).parents[1] / "data/adx14_talib_reference.json").read_text())


def panel(case):
    index = pd.bdate_range("2020-01-01", periods=len(case["close"]))
    return {k: pd.DataFrame({"A": case[k]}, index=index, dtype=float) for k in ["high", "low", "close"]}


@pytest.mark.parametrize("case", REFERENCE["cases"], ids=lambda x: x["name"])
def test_matches_independent_talib_reference_including_tiny_quote_units(case):
    result = Registry().compute("core_equity_adx_14", panel(case))
    expected = np.array(case["adx14"], dtype=float)
    np.testing.assert_allclose(result.A, expected, rtol=0, atol=1e-11, equal_nan=True)
    assert result.iloc[:27].isna().all().all()
    assert result.iloc[27:].notna().all().all()
    assert REFERENCE["unstable_period"] == 0
    assert Registry().get("core_equity_adx_14").meta["stage"] == "research"


def test_gaps_restart_full_warmup_instead_of_filling_or_compressing_sessions():
    data = panel(REFERENCE["cases"][0])
    for frame in data.values():
        frame.iloc[40] = np.nan
    result = Registry().compute("core_equity_adx_14", data)
    assert result.iloc[40:68].isna().all().all() and np.isfinite(result.iloc[68, 0])
    np.testing.assert_allclose(result.A, np.array(REFERENCE["gap_reference"]["adx14"], float),
        atol=1e-11, rtol=0, equal_nan=True)
    segment = {k: v.iloc[41:] for k, v in data.items()}
    pd.testing.assert_frame_equal(Registry().compute("core_equity_adx_14", segment), result.iloc[41:])


def test_prefix_and_future_perturbation_do_not_change_prior_adx():
    data = panel(REFERENCE["cases"][0])
    reg = Registry()
    expected = reg.compute("core_equity_adx_14", data)
    shorter = {k: v.iloc[:70] for k, v in data.items()}
    pd.testing.assert_frame_equal(reg.compute("core_equity_adx_14", shorter), expected.iloc[:70])
    for frame in data.values():
        frame.iloc[70:] *= 10
    pd.testing.assert_frame_equal(reg.compute("core_equity_adx_14", data).iloc[:70], expected.iloc[:70])


def test_constant_share_unit_scaling_leaves_dimensionless_strength_unchanged():
    data = panel(REFERENCE["cases"][0])
    reg = Registry()
    expected = reg.compute("core_equity_adx_14", data)
    actual = reg.compute("core_equity_adx_14", {k: v / 10 for k, v in data.items()})
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-11, equal_nan=True)


@pytest.mark.parametrize("change", ["misaligned", "unsorted", "inconsistent"])
def test_bad_hlc_data_contract_rejected(change):
    data = panel(REFERENCE["cases"][0])
    if change == "misaligned":
        data["high"] = data["high"].iloc[1:]
    elif change == "unsorted":
        data = {k: v.iloc[::-1] for k, v in data.items()}
    else:
        data["high"].iloc[35] = data["low"].iloc[35] - 1
    with pytest.raises(RegistryError):
        Registry().compute("core_equity_adx_14", data)
