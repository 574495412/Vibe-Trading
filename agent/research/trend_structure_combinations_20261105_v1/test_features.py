import numpy as np
import pandas as pd
from .features import calculate


def panel(values):
    p = pd.DataFrame({'A': values}, index=pd.bdate_range('2020-01-01', periods=len(values)))
    return p, p * 0 + 1000000, p * 0 + 1, p * 0 == 1


def test_medium_endpoint_skip_and_peak_includes_current():
    p, v, s, n = panel(100 * np.exp(np.arange(320) * .001))
    r = calculate(p, v, s, n)
    assert abs(r['S'].iloc[-1, 0] - np.expm1(.105)) < 1e-12
    assert r['H'].iloc[-1, 0] == 1
    p.iloc[-1, 0] *= 2
    changed = calculate(p, v, s, n)
    assert changed['S'].iloc[-1, 0] == r['S'].iloc[-1, 0]
    assert changed['H'].iloc[-1, 0] == 1


def test_real_split_preserves_characteristics():
    p, v, s, n = panel(100 + np.sin(np.arange(320) / 17) * 10)
    expected = calculate(p, v, s, n)
    p.iloc[210:] /= 2; s.iloc[210, 0] = 2
    actual = calculate(p, v, s, n)
    for k in ['S', 'H', 'M12']:
        np.testing.assert_allclose(actual[k], expected[k], atol=1e-12, equal_nan=True)


def test_missing_and_structural_events_never_backfill_earlier_signals():
    p, v, s, n = panel(np.arange(560) + 100.)
    prior = calculate(p, v, s, n)
    n.iloc[300, 0] = True; p.iloc[305, 0] = np.nan
    after = calculate(p, v, s, n)
    np.testing.assert_allclose(prior['H'].iloc[:300], after['H'].iloc[:300], equal_nan=True)
    assert not after['known'].iloc[300:558, 0].any()
    assert after['known'].iloc[558, 0]


def test_future_split_does_not_change_historical_peak_ratio():
    p, v, s, n = panel(np.arange(340) + 100.)
    initial = calculate(p, v, s, n)
    s.iloc[320, 0] = 10; p.iloc[320:] /= 10
    after = calculate(p, v, s, n)
    for k in ['S', 'H', 'M12']:
        np.testing.assert_allclose(initial[k].iloc[:320], after[k].iloc[:320], equal_nan=True)


def test_flat_positive_volume_prices_are_known():
    p, v, s, n = panel(np.full(300, 100.))
    r = calculate(p, v, s, n)
    assert r['known'].iloc[-1, 0] and r['S'].iloc[-1, 0] == 0 and r['H'].iloc[-1, 0] == 1
