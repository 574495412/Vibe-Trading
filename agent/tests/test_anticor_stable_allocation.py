"""Minimal numerical counterexample and source-equation conservation checks."""
import json

import numpy as np
import pandas as pd
import pytest

from src.quantlib import anticor_allocation as original
from src.quantlib import anticor_stable_allocation as stable


def frame(values):
    data = np.asarray(values, dtype=float)
    return pd.DataFrame(data, index=pd.bdate_range('2024-01-02', periods=len(data)),
                        columns=[f's{i}' for i in range(data.shape[1])])


def test_actual_float_cancellation_counterexample_preserves_claims_and_flows():
    weights = np.array([.1, .45, .45])
    matrix = np.array([[0., .41, .25], [0., 0., 0.], [0., 0., 0.]])
    means = np.array([3., 2., 1.])
    old, claims, flows = original._claim_transfer(weights, matrix, means)
    new, new_claims, new_flows = stable._stable_claim_transfer(weights, matrix, means)
    assert old[0] == -1.3877787807814457e-17
    assert flows[0].sum() == .10000000000000002
    assert new[0] == 0.
    np.testing.assert_array_equal(new_claims, claims)
    np.testing.assert_array_equal(new_flows, flows)
    np.testing.assert_array_equal(new[1:], old[1:])
    assert abs(new.sum() - weights.sum()) < 1e-12
    assert np.max(abs(new - old)) < 1e-12


@pytest.mark.parametrize('assets', [2, 3, 10])
def test_arbitrary_nonnegative_claims_conserve_mass_and_source_math(assets):
    rng = np.random.default_rng(499 + assets)
    for _ in range(100):
        weights = rng.uniform(.01, 1., assets)
        weights /= weights.sum()  # Generate a synthetic input simplex only.
        matrix = rng.uniform(-1., 1., (assets, assets))
        means = rng.uniform(.5, 1.5, assets)
        old, claims, flows = original._claim_transfer(weights, matrix, means)
        new, new_claims, new_flows = stable._stable_claim_transfer(weights, matrix, means)
        np.testing.assert_array_equal(new_claims, claims)
        np.testing.assert_array_equal(new_flows, flows)
        assert (new >= 0.).all()
        assert abs(new.sum() - weights.sum()) < 1e-12
        assert np.max(abs(new - old)) < 1e-12
        for i in range(assets):
            retained = 0. if sum(claims[i]) > 0. else weights[i]
            # Axis reductions and a strided column reduction can differ by
            # one ulp; the predeclared source-equation parity is 1e-12.
            assert abs(new[i] - (retained + flows[:, i].sum())) < 1e-12


def test_no_outgoing_donor_retains_weight_and_receives_incoming():
    new, _, _ = stable._stable_claim_transfer(
        np.array([.5, .5]), np.array([[0., 1.], [0., 0.]]), np.array([2., 1.]))
    np.testing.assert_array_equal(new, [0., 1.])


def test_driver_preserves_v1_golden_final_update_and_diagnostics():
    data = frame([[1, 4], [3, 2], [6, 1], [4, 3]])
    expected, old_diagnostic = original.anticorrelation_allocation(data, window=2)
    weights, diagnostic = stable.anticorrelation_stable_allocation(data, window=2)
    pd.testing.assert_series_equal(weights, expected, check_exact=True)
    assert diagnostic.pop('numeric_extension') == 'stable_retained_plus_incoming'
    assert diagnostic == old_diagnostic
    assert diagnostic['terminal_next_day_update_applied']
    json.dumps(diagnostic, allow_nan=False)


def test_old_unknown_window_keeps_weight_state_and_calendar():
    data = frame([[1, 4], [3, 2], [6, 1], [4, 3], [np.nan, 1]] + [[1, 1]] * 5)
    weights, diagnostic = stable.anticorrelation_stable_allocation(data, window=2)
    np.testing.assert_array_equal(weights, [0., 1.])
    assert diagnostic['incomplete_window_steps'] == 4
    assert diagnostic['complete_window_steps'] == 3
    assert diagnostic['history_rows'] == 10


def test_final_unknown_stays_unknown_and_warmup_is_unchanged():
    weights, diagnostic = stable.anticorrelation_stable_allocation(frame(np.ones((59, 2))))
    np.testing.assert_array_equal(weights, [.5, .5])
    assert diagnostic['warmup']
    data = frame(np.ones((80, 2)))
    data.iloc[-1, 0] = np.nan
    with pytest.raises(ValueError, match='UNKNOWN_ANTICOR_CURRENT_PATTERN'):
        stable.anticorrelation_stable_allocation(data)


def test_negative_terminal_guard_is_not_replaced_by_clipping(monkeypatch):
    negative = np.array([-5e-13, 1 + 5e-13])
    monkeypatch.setattr(stable, '_stable_claim_transfer', lambda *args:
                        (negative.copy(), np.zeros((2, 2)), np.zeros((2, 2))))
    with pytest.raises(ValueError, match='NEGATIVE_TERMINAL_WEIGHT'):
        stable.anticorrelation_stable_allocation(frame(np.ones((4, 2))), window=2)
    np.testing.assert_array_equal(negative, [-5e-13, 1 + 5e-13])


def test_infinite_correlation_guard_is_unchanged():
    with pytest.raises(ValueError, match='INFINITE_CORRELATION'):
        stable._stable_claim_transfer(np.array([.5, .5]), np.array([[0., np.inf], [0., 0.]]), np.ones(2))
