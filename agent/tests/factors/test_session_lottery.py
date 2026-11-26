"""Formula parity, missing-window propagation and causal equity-session clocks."""

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError


def data():
    rng = np.random.default_rng(314)
    dates = pd.bdate_range("2020-01-02", periods=110)
    values = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.02, (110, 3)), axis=0))
    close = pd.DataFrame(values, index=dates, columns=["A", "B", "BTCUSDT"])
    benchmark = pd.DataFrame({s: close.BTCUSDT for s in close})
    return {"close": close, "benchmark_close": benchmark}


@pytest.mark.parametrize("equity,crypto", [("core_equity_neg_max_return_7", "core_crypto_neg_max_return_7"),
    ("core_equity_neg_salience_30", "core_crypto_neg_salience_30")])
def test_original_formula_parity_by_observation_slots_without_fake_weekend_prices(equity, crypto):
    panel = data()
    reg = Registry()
    result = reg.compute(equity, panel)
    continuous = panel["close"].copy()
    continuous.index = pd.date_range("2020-01-01", periods=len(continuous), tz="UTC")
    reference = reg.compute(crypto, {"close": continuous})
    np.testing.assert_allclose(result[["A", "B"]], reference[["A", "B"]], atol=1e-15, rtol=0, equal_nan=True)
    assert reg.get(equity).meta["stage"] == "research"
    assert reg.get(crypto).meta["stage"] == "validated"


@pytest.mark.parametrize("factor,window", [("core_equity_neg_max_return_7", 7), ("core_equity_neg_salience_30", 30)])
def test_missing_interior_prices_remain_unknown_and_future_rows_do_not_change_prefix(factor, window):
    panel = data()
    panel["close"].iloc[45, 0] = np.nan
    reg = Registry()
    result = reg.compute(factor, panel)
    assert result.iloc[45:46 + window, 0].isna().all()
    assert np.isfinite(result.iloc[46 + window, 0])
    shorter = {k: v.iloc[:81] for k, v in panel.items()}
    pd.testing.assert_frame_equal(reg.compute(factor, shorter), result.iloc[:81])


def test_benchmark_gap_censors_salience_and_misalignment_is_rejected():
    panel = data()
    panel["benchmark_close"].iloc[45, 1] = 0
    result = Registry().compute("core_equity_neg_salience_30", panel)
    assert result.iloc[45:76, 1].isna().all()
    panel["benchmark_close"] = panel["benchmark_close"].iloc[1:]
    with pytest.raises(RegistryError, match="identical"):
        Registry().compute("core_equity_neg_salience_30", panel)
