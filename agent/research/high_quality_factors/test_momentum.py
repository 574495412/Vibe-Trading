"""Independent mathematical and causal checks for the frozen proxy."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.momentum import momentum_252_21


def _prices() -> pd.DataFrame:
    rng = np.random.default_rng(842)
    returns = rng.normal(0.0003, 0.01, (300, 6))
    return pd.DataFrame(
        100.0 * np.exp(returns.cumsum(axis=0)),
        index=pd.bdate_range("2022-01-03", periods=300),
        columns=["A", "B", "C", "D", "E", "F"],
    )


def test_formula_warmup_and_skipped_month() -> None:
    prices = _prices()
    result = momentum_252_21(prices)
    assert result.iloc[:252].isna().all().all()
    raw = prices.iloc[-22] / prices.iloc[-253] - 1
    expected = (raw - raw.mean()) / raw.std(ddof=1)
    np.testing.assert_allclose(result.iloc[-1], expected, rtol=1e-12, atol=1e-12)
    changed = prices.copy()
    changed.iloc[-21:, :] *= 1.25
    pd.testing.assert_series_equal(momentum_252_21(changed).iloc[-1], result.iloc[-1])


@pytest.mark.parametrize("offset", [0, 21, 252])
@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf, 0.0, -2.0])
def test_invalid_price_does_not_contaminate_peers(offset: int, invalid: float) -> None:
    prices = _prices()
    prices.iloc[-1 - offset, 0] = invalid
    result = momentum_252_21(prices).iloc[-1]
    raw = prices.iloc[-22, 1:] / prices.iloc[-253, 1:] - 1
    expected = (raw - raw.mean()) / raw.std(ddof=1)
    assert pd.isna(result.iloc[0])
    np.testing.assert_allclose(result.iloc[1:], expected, rtol=1e-12, atol=1e-12)


def test_membership_applies_at_signal_time_before_standardization() -> None:
    prices = _prices()
    eligible = pd.DataFrame(True, index=prices.index, columns=prices.columns, dtype="boolean")
    eligible.iloc[:-1, 1] = False  # prior membership does not erase price history
    eligible.iloc[-1, 0] = pd.NA
    result = momentum_252_21(prices, eligible=eligible).iloc[-1]
    raw = prices.iloc[-22, 1:] / prices.iloc[-253, 1:] - 1
    expected = (raw - raw.mean()) / raw.std(ddof=1)
    assert pd.isna(result.iloc[0])
    np.testing.assert_allclose(result.iloc[1:], expected, rtol=1e-12, atol=1e-12)


def test_future_data_cannot_change_previous_scores() -> None:
    prices = _prices()
    baseline = momentum_252_21(prices)
    altered = prices.copy()
    altered.iloc[280:, ::2] = np.nan
    altered.iloc[280:, 1::2] *= 100
    pd.testing.assert_frame_equal(momentum_252_21(altered).iloc[:280], baseline.iloc[:280])
    pd.testing.assert_frame_equal(momentum_252_21(prices.iloc[:280]), baseline.iloc[:280])


def test_undefined_cross_section_and_malformed_inputs() -> None:
    prices = _prices()
    same_return = pd.DataFrame(
        np.repeat(prices.iloc[:, :1].to_numpy(), 6, axis=1),
        index=prices.index, columns=prices.columns,
    )
    assert momentum_252_21(same_return).isna().all().all()
    with pytest.raises(ValueError, match="increasing"):
        momentum_252_21(prices.iloc[::-1])
    with pytest.raises(ValueError, match="same dates"):
        momentum_252_21(prices, eligible=pd.DataFrame(True, index=prices.index, columns=prices.columns[::-1]))
    with pytest.raises(ValueError, match="boolean"):
        momentum_252_21(prices, eligible=pd.DataFrame(1, index=prices.index, columns=prices.columns))


def test_overflowed_cross_section_never_becomes_finite_zero_scores() -> None:
    prices = pd.DataFrame(1.0, index=pd.bdate_range("2020-01-01", periods=254),
                          columns=["A", "B", "C"])
    prices.iloc[-23] = [2., 3., 4.]
    prices.iloc[-22] = [1e200, 2e200, 3e200]
    result = momentum_252_21(prices)
    assert result.iloc[-1].isna().all()
    # An earlier unaffected row remains governed by its actual input rather
    # than being disabled by a later overflow.
    np.testing.assert_allclose(result.iloc[-2], [-1., 0., 1.])
