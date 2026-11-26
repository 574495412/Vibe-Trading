"""Economic-rule arithmetic and causal support tests, without an account engine."""
import json
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.quantlib import corn_allocation as module
from src.quantlib.corn_allocation import correlation_driven_allocation as allocate


def frame(values):
    values = np.asarray(values, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    return pd.DataFrame(values, index=pd.bdate_range('2023-01-03', periods=len(values)),
                        columns=[f's{i}' for i in range(values.shape[1])])


def scalar_correlation(left, right):
    x = [float(v) for v in left]
    y = [float(v) for v in right]
    mx, my = math.fsum(x) / len(x), math.fsum(y) / len(y)
    numerator = math.fsum((a-mx)*(b-my) for a, b in zip(x, y))
    divisor = math.sqrt(math.fsum((a-mx)**2 for a in x) * math.fsum((b-my)**2 for b in y))
    return numerator / divisor if divisor else None


def test_default_matching_and_scalar_pearson():
    data = frame(np.random.default_rng(917).uniform(.8, 1.2, (27, 3)))
    weights, diagnostic = allocate(data)
    query = data.iloc[-5:].to_numpy().reshape(-1)
    expected = []
    for i in range(5, len(data)):
        corr = scalar_correlation(query, data.iloc[i-5:i].to_numpy().reshape(-1))
        assert abs(corr - diagnostic['candidate_correlations'][i-5]) < 1e-14
        if corr >= .1:
            expected.append(i)
    assert expected == diagnostic['matched_indices']
    assert diagnostic['matched_dates'] == [data.index[i].date().isoformat() for i in expected]
    assert list(weights.index) == list(data.columns)
    assert weights.ge(0).all() and weights.sum() <= 1. + 1e-10
    json.dumps(diagnostic, allow_nan=False)


def test_one_known_target_chooses_best_asset():
    weights, diagnostic = allocate(frame([[1.2, .8]] * 6))
    np.testing.assert_allclose(weights, [1., 0.], atol=1e-12)
    assert diagnostic['matched_indices'] == [5]
    assert diagnostic['kkt_error'] <= 1e-7
    assert diagnostic['cash_mass'] == 0.


def test_all_losing_observed_targets_choose_cash():
    weights, diagnostic = allocate(frame([[.9, .8]] * 9))
    np.testing.assert_allclose(weights, [0., 0.], atol=1e-12)
    assert diagnostic['cash_mass'] == 1.
    assert diagnostic['status'] == 'optimized'
    assert diagnostic['mean_matched_log_growth'] == 0.


def test_analytic_one_asset_interior_optimum_keeps_cash():
    # Targets3 and.5 have maximum at w=.75; normalizing would destroy optimum.
    weights, diagnostic = allocate(frame([1., 2., 3., .5]), window=2, rho=-1.)
    np.testing.assert_allclose(weights, [.75], atol=2e-7)
    assert diagnostic['cash_mass'] == pytest.approx(.25, abs=2e-7)
    assert diagnostic['matched_indices'] == [2, 3]
    assert diagnostic['kkt_error'] <= 1e-7


def test_flat_correlation_no_match_is_source_uniform_not_reference():
    data = frame(np.ones((9, 3)))
    reference = pd.Series([.1, .2, 0.], index=data.columns)
    weights, diagnostic = allocate(data, reference)
    np.testing.assert_array_equal(weights, np.full(3, 1/3))
    assert diagnostic['no_match'] and not diagnostic['solver_called']
    assert diagnostic['zero_variance_correlations'] == 4
    assert diagnostic['candidate_correlations'] == [None] * 4
    json.dumps(diagnostic, allow_nan=False)


@pytest.mark.parametrize('size', [0, 1, 5])
def test_source_short_history_preserves_reference_cash(size):
    data = frame(np.ones((size, 2)))
    reference = pd.Series([.2, .3], index=data.columns)
    weights, diagnostic = allocate(data, reference)
    np.testing.assert_array_equal(weights, reference)
    assert diagnostic['warmup'] and not diagnostic['solver_called']
    assert diagnostic['cash_mass'] == .5


def test_short_history_default_reference_is_uniform():
    weights, diagnostic = allocate(frame([[1.1, .9]]))
    np.testing.assert_array_equal(weights, [.5, .5])
    assert diagnostic['status'] == 'warmup_reference'


@pytest.mark.parametrize('bad', [np.nan, np.inf, 0., -.1])
def test_invalid_current_pattern_never_falls_back(bad):
    data = frame([[1.2, .8]] * 8)
    data.iloc[-2, 0] = bad
    with pytest.raises(ValueError, match='UNKNOWN_CORN_CURRENT_PATTERN'):
        allocate(data)


def test_unknown_historical_window_is_excluded_without_compressing_dates():
    data = frame([[1.2, .8]] * 11)
    data.iloc[2, 0] = np.nan
    weights, diagnostic = allocate(data)
    assert diagnostic['invalid_candidate_windows'] == 3
    assert diagnostic['candidate_indices'] == [8, 9, 10]
    assert diagnostic['matched_indices'] == [8, 9, 10]
    assert diagnostic['matched_dates'] == [data.index[i].date().isoformat() for i in [8, 9, 10]]
    assert weights['s0'] == 1.


def test_invalid_old_target_is_not_substituted_with_relative_one():
    data = frame([[1.2, .8]] * 13)
    data.iloc[5, 1] = np.nan
    _, diagnostic = allocate(data)
    # Targets5..10 involve the unknown row in pattern or target, not11..12.
    assert diagnostic['invalid_candidate_windows'] == 6
    assert diagnostic['matched_indices'] == [11, 12]


def test_matched_target_below_floor_is_unknown_not_removed():
    data = frame([[.00005, 1.2]] * 7)
    with pytest.raises(ValueError, match='MATCHED_TARGET_BELOW_SOURCE_FLOOR'):
        allocate(data)


def test_floor_boundary_remains_feasible_source_domain():
    weights, diagnostic = allocate(frame([[.0001, 1.2]] * 6))
    np.testing.assert_allclose(weights, [0., 1.], atol=1e-12)
    assert diagnostic['kkt_error'] <= 1e-7


def test_future_mutation_cannot_change_completed_prefix_allocation():
    data = frame(np.random.default_rng(11).uniform(.8, 1.2, (36, 3)))
    cutoff = data.index[24]
    expected, before = allocate(data.loc[:cutoff])
    future = data.copy()
    future.loc[future.index > cutoff] = np.nan
    observed, after = allocate(future.loc[:cutoff])
    pd.testing.assert_series_equal(expected, observed)
    assert before == after
    assert max(before['matched_indices'], default=0) <= 24


def test_exact_threshold_and_signed_correlation_are_not_toleranced():
    data = frame([1., 2., 3., .5])
    _, diagnostic = allocate(data, window=2, rho=-1.)
    raw = diagnostic['candidate_correlations'][0]
    assert raw < -.999999999999
    assert diagnostic['matched_indices'] == [2, 3]
    _, boundary = allocate(data, window=2, rho=raw)
    assert boundary['matched_indices'] == [2, 3]
    _, stricter = allocate(data, window=2, rho=np.nextafter(raw, 1.))
    assert stricter['matched_indices'] == []


@pytest.mark.parametrize('change', ['nonframe', 'duplicate_dates', 'unsorted', 'timezone', 'intraday', 'duplicate_assets'])
def test_invalid_axes_are_rejected(change):
    data = frame([[1.2, .8]] * 7)
    if change == 'nonframe': data = data['s0']
    elif change == 'duplicate_dates': data.index = [data.index[0]] * len(data)
    elif change == 'unsorted': data = data.iloc[::-1]
    elif change == 'timezone': data.index = data.index.tz_localize('UTC')
    elif change == 'intraday': data.index += pd.Timedelta(hours=1)
    elif change == 'duplicate_assets': data.columns = ['x', 'x']
    with pytest.raises(ValueError, match='ratio frame'):
        allocate(data)


@pytest.mark.parametrize('parameters', [dict(window=True), dict(window=1), dict(window=2.),
                                       dict(rho=True), dict(rho=np.nan), dict(rho=1.01)])
def test_invalid_source_parameters(parameters):
    with pytest.raises(ValueError):
        allocate(frame([[1.2, .8]] * 7), **parameters)


@pytest.mark.parametrize('reference', [[-.01, .2], [.8, .3], [np.nan, 0.]])
def test_invalid_reference_cash_contract(reference):
    data = frame([[1.2, .8]] * 3)
    with pytest.raises(ValueError, match='reference'):
        allocate(data, pd.Series(reference, index=data.columns))


def test_reference_labels_must_match_exactly():
    with pytest.raises(ValueError, match='reference asset labels'):
        allocate(frame([[1.2, .8]] * 3), pd.Series([1.], index=['absent']))


def test_one_deterministic_solve_has_analytic_jacobian(monkeypatch):
    real = module.minimize
    calls = []
    def wrapped(objective, initial, **kwargs):
        calls.append((initial.copy(), kwargs))
        point = np.array([.3, .4])
        h = 1e-6
        numeric = np.array([(objective(point + np.eye(2)[i]*h) -
                             objective(point - np.eye(2)[i]*h))/(2*h) for i in range(2)])
        np.testing.assert_allclose(kwargs['jac'](point), numeric, atol=1e-10)
        return real(objective, initial, **kwargs)
    monkeypatch.setattr(module, 'minimize', wrapped)
    allocate(frame([[1.2, .8]] * 8))
    assert len(calls) == 1
    np.testing.assert_array_equal(calls[0][0], [.5, .5])
    assert calls[0][1]['options'] == dict(maxiter=2000, ftol=1e-12)


def test_failed_solver_is_unknown_without_retry_or_zero_fallback(monkeypatch):
    calls = []
    def fail(*args, **kwargs):
        calls.append(1)
        return SimpleNamespace(success=False, status=9, message='iteration limit', x=np.zeros(2))
    monkeypatch.setattr(module, 'minimize', fail)
    with pytest.raises(ValueError, match='UNKNOWN_CORN_SOLVER:9'):
        allocate(frame([[1.2, .8]] * 8))
    assert calls == [1]


@pytest.mark.parametrize('weights', [[0., 0.], [.8, .3], [np.nan, .5]])
def test_unsound_successful_solver_point_cannot_be_promoted(monkeypatch, weights):
    monkeypatch.setattr(module, 'minimize', lambda *a, **k:
                        SimpleNamespace(success=True, status=0, message='fake success', nit=1, x=np.array(weights)))
    with pytest.raises(ValueError, match='UNKNOWN_CORN_'):
        allocate(frame([[1.2, .8]] * 7))


def test_only_tiny_bound_roundoff_is_clipped_without_normalization(monkeypatch):
    monkeypatch.setattr(module, 'minimize', lambda *a, **k:
                        SimpleNamespace(success=True, status=0, message='fixture', nit=1,
                                        x=np.array([1.-5e-13, 5e-13])))
    weights, diagnostic = allocate(frame([[1.2, .8]] * 7))
    np.testing.assert_array_equal(weights, [1., 0.])
    assert diagnostic['feasibility_error'] == 0.
