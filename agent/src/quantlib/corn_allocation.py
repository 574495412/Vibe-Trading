"""Causal single-expert CORN arithmetic for the native allocation interface.

This independently implements pinned source mathematics. It neither imports
the source package nor computes a financial account. The caller owns the
admitted complete session calendar, price units and observation cutoff.
"""
import math

import numpy as np
import pandas as pd
from scipy.optimize import minimize


_FLOOR = .0001
_FEASIBILITY = 1e-10
_KKT = 1e-7
_TINY_CLIP = 1e-12


def _reference(columns, reference_weights):
    if reference_weights is None:
        return np.full(len(columns), 1. / len(columns))
    if (not isinstance(reference_weights, pd.Series)
            or not reference_weights.index.is_unique
            or set(reference_weights.index) != set(columns)):
        raise ValueError('Exact CORN reference asset labels required')
    weights = reference_weights.reindex(columns).to_numpy(dtype=float)
    if (not np.isfinite(weights).all() or (weights < 0).any()
            or float(weights.sum()) > 1. + _FEASIBILITY):
        raise ValueError('Known long-only CORN reference with mass at most one required')
    return weights


def _correlation(query, pattern):
    # A zero-variance window is an unmatched source correlation, not a signal
    # to fill an unknown observation or invent a price relative of one.
    if (query == query[0]).all() or (pattern == pattern[0]).all():
        return None
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        result = float(np.corrcoef(query, pattern)[0, 1])
    if not math.isfinite(result):
        raise ValueError('UNKNOWN_CORN_UNREPRESENTABLE_CORRELATION')
    return result


def _certificate(weights, gradient):
    mass = float(weights.sum())
    feasibility = max(0., -float(weights.min()), float(weights.max()) - 1., mass - 1.)
    active = weights > 0.
    multiplier = max(0., float(gradient[active].mean())) if active.any() else 0.
    stationarity = float(np.abs(gradient[active] - multiplier).max()) if active.any() else 0.
    inactive = max(0., float((gradient[~active] - multiplier).max())) if (~active).any() else 0.
    complementarity = abs(multiplier * (1. - mass))
    return dict(feasibility_error=feasibility, kkt_error=max(stationarity, inactive, complementarity),
                budget_multiplier=multiplier, stationarity_error=stationarity,
                inactive_dual_error=inactive, budget_complementarity_error=complementarity,
                gradient=[float(x) for x in gradient])


def correlation_driven_allocation(relatives, reference_weights=None, *, window=5, rho=.1):
    """Return source cash-admitting CORN weights and JSON-safe diagnostics.

``relatives`` retains its actual ordered daily index, including unknown rows.
For each target position i from window through n-1, the candidate consists
of rows i-window:i and target row i. Query rows are the final ``window`` rows.
Only wholly observed positive pattern-and-target candidates participate.
This complete-window rule is an explicit local input adaptation; no calendar
compression or upstream REPLACE_MISSING is used.

The pinned source is one expert, not the CORN-U/K ensemble. Its default
opt_weights permits implicit cash: w>=0 and sum(w)<=1. A deterministic single
SLSQP solve certifies the same log objective on the admitted concave domain;
unsuccessful solving or certification raises UNKNOWN rather than retrying.
"""
    if (not isinstance(relatives, pd.DataFrame) or relatives.shape[1] < 1
            or not relatives.columns.is_unique
            or not isinstance(relatives.index, pd.DatetimeIndex)
            or relatives.index.tz is not None or relatives.index.hasnans
            or not relatives.index.is_unique or not relatives.index.is_monotonic_increasing
            or not relatives.index.equals(relatives.index.normalize())):
        raise ValueError('Ordered naive actual-session CORN ratio frame required')
    if (isinstance(window, (bool, np.bool_)) or not isinstance(window, (int, np.integer))
            or window < 2):
        raise ValueError('CORN integer window at least two required')
    if (isinstance(rho, (bool, np.bool_))
            or not isinstance(rho, (int, float, np.integer, np.floating))
            or not math.isfinite(float(rho)) or not -1. <= rho <= 1.):
        raise ValueError('Finite CORN rho between minus and plus one required')
    values = relatives.to_numpy(dtype=float)
    reference = _reference(relatives.columns, reference_weights)
    n, m = values.shape
    diagnostic = dict(method='single_expert_CORN', window=int(window), rho=float(rho),
                      history_rows=int(n), assets=int(m), solver_called=False,
                      warmup=False, no_match=False, matched_indices=[], matched_dates=[],
                      matched_correlations=[], candidate_indices=[], candidate_dates=[],
                      candidate_correlations=[], invalid_candidate_windows=0,
                      zero_variance_correlations=0, matched_count=0,
                      source_floor=_FLOOR, historical_objective_is_not_account_return=True)
    if n <= window:
        diagnostic.update(warmup=True, status='warmup_reference',
                          sum_weights=float(reference.sum()), cash_mass=max(0., 1. - float(reference.sum())))
        return pd.Series(reference.copy(), index=relatives.columns, name='weight'), diagnostic
    valid = np.isfinite(values) & (values > 0.)
    if not valid[-window:].all():
        raise ValueError('UNKNOWN_CORN_CURRENT_PATTERN')
    query = values[-window:].reshape(-1)
    targets = []
    for i in range(int(window), n):
        if not valid[i-window:i+1].all():
            diagnostic['invalid_candidate_windows'] += 1
            continue
        correlation = _correlation(query, values[i-window:i].reshape(-1))
        date = relatives.index[i].date().isoformat()
        diagnostic['candidate_indices'].append(int(i))
        diagnostic['candidate_dates'].append(date)
        diagnostic['candidate_correlations'].append(correlation)
        if correlation is None:
            diagnostic['zero_variance_correlations'] += 1
        elif correlation >= rho:
            diagnostic['matched_indices'].append(int(i))
            diagnostic['matched_dates'].append(date)
            diagnostic['matched_correlations'].append(float(correlation))
            targets.append(values[i])
    diagnostic['matched_count'] = len(targets)
    if not targets:
        weights = np.full(m, 1. / m)
        diagnostic.update(no_match=True, status='no_match_uniform',
                          sum_weights=float(weights.sum()), cash_mass=max(0., 1. - float(weights.sum())))
        return pd.Series(weights, index=relatives.columns, name='weight'), diagnostic
    observed = np.asarray(targets, dtype=float)
    if (observed < _FLOOR).any():
        raise ValueError('UNKNOWN_CORN_MATCHED_TARGET_BELOW_SOURCE_FLOOR')
    difference = observed - 1.

    def objective(weights):
        growth = 1. + difference @ weights
        return -float(np.log(np.maximum(growth, _FLOOR)).mean())

    def jacobian(weights):
        growth = 1. + difference @ weights
        # The floor is inactive throughout the admitted feasible interior.
        # Its exact derivative is zero if SLSQP probes below that domain.
        factor = np.where(growth >= _FLOOR, 1. / np.maximum(growth, _FLOOR), 0.)
        return -(difference * factor[:, None]).mean(axis=0)

    diagnostic['solver_called'] = True
    result = minimize(objective, np.full(m, 1. / m), jac=jacobian,
                      bounds=[(0., 1.)] * m,
                      constraints=[dict(type='ineq', fun=lambda w: 1. - float(w.sum()),
                                        jac=lambda w: -np.ones(m))],
                      method='SLSQP', options=dict(maxiter=2000, ftol=1e-12))
    if not result.success:
        raise ValueError(f'UNKNOWN_CORN_SOLVER:{result.status}:{result.message}')
    weights = np.asarray(result.x, dtype=float).copy()
    if weights.shape != (m,) or not np.isfinite(weights).all():
        raise ValueError('UNKNOWN_CORN_SOLVER_NONFINITE_WEIGHTS')
    weights[np.abs(weights) <= _TINY_CLIP] = 0.
    weights[np.abs(weights - 1.) <= _TINY_CLIP] = 1.
    growth = 1. + difference @ weights
    if not np.isfinite(growth).all() or (growth <= 0.).any():
        raise ValueError('UNKNOWN_CORN_NONPOSITIVE_CERTIFIED_GROWTH')
    gradient = (difference / growth[:, None]).mean(axis=0)
    certificate = _certificate(weights, gradient)
    if ((weights < 0.).any() or certificate['feasibility_error'] > _FEASIBILITY
            or certificate['kkt_error'] > _KKT or not np.isfinite(gradient).all()):
        raise ValueError(f'UNKNOWN_CORN_OPTIMALITY_CERTIFICATE:{certificate}')
    diagnostic.update(certificate, status='optimized',
                      solver_success=True, solver_status=int(result.status),
                      solver_iterations=int(result.nit), solver_message=str(result.message),
                      sum_weights=float(weights.sum()), cash_mass=max(0., 1. - float(weights.sum())),
                      mean_matched_log_growth=float(np.log(np.maximum(growth, _FLOOR)).mean()))
    return pd.Series(weights, index=relatives.columns, name='weight'), diagnostic
