"""Causal-clock and unchanged-core checks for the local equity migration."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


FILE = Path(__file__).resolve().parents[1] / "research/crypto_equity_transfer_20261109_v1/signal_engine.py"


def module():
    spec = importlib.util.spec_from_file_location("crypto_equity_signal_test", FILE)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def data():
    dates = pd.bdate_range("2020-01-01", periods=750)
    rng = np.random.default_rng(42)
    result = {}
    for name in ["A.US", "B.US", "C.US"]:
        p = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.02, len(dates))))
        result[name] = pd.DataFrame({"close": p, "high": p * 1.01, "low": p * 0.99,
            "total_return": p / 100, "active": (np.arange(len(dates)) >= 400).astype(int),
            "core_member": 1, "allocation_weight": 1 / 3,
            "month_end": dates.month != pd.Series(dates.month).shift(-1).to_numpy()}, index=dates)
    return result


@pytest.mark.parametrize("policy", ["pullback", "breakout"])
def test_future_perturbations_and_midweek_truncation_preserve_observed_targets(policy):
    obj, frames = module(), data()
    obj.POLICY = policy
    reference = obj.SignalEngine().generate_target_panel(frames)
    assert reference.to_numpy().sum() > 0
    for cut in [511, 599, 643]:
        truncated = {s: f.iloc[:cut].copy() for s, f in frames.items()}
        pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(truncated), reference.iloc[:cut])
        perturbed = {s: f.copy() for s, f in frames.items()}
        for f in perturbed.values():
            f.iloc[cut:, f.columns.get_indexer(["close", "high", "low", "total_return"])] *= 3
        pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(perturbed).iloc[:cut], reference.iloc[:cut])
    assert np.isfinite(reference).all().all()
    assert reference.sum(axis=1).le(1 + 1e-12).all()
    assert reference.iloc[:400].eq(0).all().all()


def test_core_removal_exits_and_does_not_redistribute_inactive_weights():
    obj, frames = module(), data()
    obj.POLICY = "pullback"
    original = obj.SignalEngine().generate_target_panel(frames)
    cut = original.index[(original["A.US"] > 0) & (original.index > original.index[450])][0]
    frames["A.US"].loc[cut:, "allocation_weight"] = 0
    actual = obj.SignalEngine().generate_target_panel(frames)
    assert actual.loc[cut:, "A.US"].eq(0).all()
    pd.testing.assert_frame_equal(actual[["B.US", "C.US"]], original[["B.US", "C.US"]])


def test_hk_core_uses_only_completed_month_end_information():
    obj, frames = module(), data()
    obj.MARKET = "HK"
    obj.POLICY = "core"
    full = obj.SignalEngine().generate_target_panel(frames)
    assert full.iloc[400:].sum(axis=1).round(12).eq(0.8).all()
    assert full.iloc[:400].eq(0).all().all()
    shorter = {s: f.iloc[:613] for s, f in frames.items()}
    pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(shorter), full.iloc[:613])


def test_incomplete_calendar_rejected_instead_of_stale_symbol_forward_fill():
    frames = data()
    frames["A.US"] = frames["A.US"].iloc[:-1]
    with pytest.raises(ValueError, match="complete common sessions"):
        module().SignalEngine().generate_target_panel(frames)
