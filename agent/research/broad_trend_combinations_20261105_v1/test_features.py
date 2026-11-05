import numpy as np
import pandas as pd
import pytest
from .features import calculate


def example(n=600):
    dates = pd.bdate_range('2020-01-01', periods=n)
    price = 100 * np.cumprod(1 + np.sin(np.arange(n) / 8) * .005 + .001)
    close = pd.DataFrame({'A': price}, index=dates)
    return close, close * 0 + 100000, close * 0 + 1, close * 0 == 1


def test_skip_and_endpoint_identity():
    close, volume, split, events = example()
    result = calculate(close, volume, split, events)
    for t in [252, 400, 599]:
        assert result['M'].iloc[t, 0] == pytest.approx(close.iloc[t - 21, 0] / close.iloc[t - 252, 0] - 1)
    revised = close.copy(); revised.iloc[-20:] *= 1.2
    assert calculate(revised, volume, split, events)['M'].iloc[-1, 0] == pytest.approx(result['M'].iloc[-1, 0])


def test_forward_split_does_not_create_momentum_or_risk():
    close, volume, split, events = example()
    original = calculate(close, volume, split, events)
    adjusted = close.copy(); adjusted.iloc[300:] /= 4
    split.iloc[300, 0] = 4
    actual = calculate(adjusted, volume, split, events)
    for key in ['M', 'V', 'R']:
        np.testing.assert_allclose(actual[key], original[key], equal_nan=True)


def test_future_changes_cannot_change_past_features():
    close, volume, split, events = example()
    old = calculate(close, volume, split, events)
    close.iloc[450:] *= 9; split.iloc[470, 0] = 3; events.iloc[480, 0] = True
    new = calculate(close, volume, split, events)
    for key in ['M', 'V', 'R', 'known']:
        pd.testing.assert_frame_equal(old[key].iloc[:450], new[key].iloc[:450])


def test_missing_session_is_not_zero_return():
    close, volume, split, events = example()
    close.iloc[300, 0] = np.nan
    out = calculate(close, volume, split, events)
    assert out['M'].iloc[299, 0] == out['M'].iloc[299, 0]
    assert out['M'].iloc[300:553].isna().all().all()
    assert np.isfinite(out['M'].iloc[553, 0])


def test_structural_break_has_only_prospective_exclusion():
    close, volume, split, events = example()
    events.iloc[300, 0] = True
    out = calculate(close, volume, split, events)
    assert np.isfinite(out['M'].iloc[299, 0])
    assert out['M'].iloc[300:552].isna().all().all()
    assert np.isfinite(out['M'].iloc[552, 0])
    split.iloc[400, 0] = 1.23
    with pytest.raises(ValueError, match='integer'):
        calculate(close, volume, split, events)
