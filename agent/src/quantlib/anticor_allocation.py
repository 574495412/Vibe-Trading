"""Fixed-source Anticor weight arithmetic; no wealth or account simulation."""
import math

import numpy as np
import pandas as pd


_MASS_TOLERANCE = 1e-10
_INTERMEDIATE_NEGATIVE_TOLERANCE = 1e-12


def _window(value):
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer))
            or value < 2):
        raise ValueError('Anticor integer window at least two required')
    return int(value)


def _population_correlations(relatives, window):
    """Source population moments, current-column i against previous-column j.

    pandas rolling means intentionally retain source cancellation behavior.
    Nonpositive/nonfinite variance pairs are undefined under the local guard;
    no variance tolerance, centered-covariance replacement or clipping is used.
    """
    previous = relatives.shift(window)
    with np.errstate(over='ignore', invalid='ignore', divide='ignore', under='ignore'):
        current_mean = relatives.rolling(window).mean()
        previous_mean = previous.rolling(window).mean()
        current_variance = (relatives ** 2).rolling(window).mean() - current_mean ** 2
        previous_variance = (previous ** 2).rolling(window).mean() - previous_mean ** 2
        n, m = relatives.shape
        correlations = np.full((n, m, m), np.nan)
        nonpositive = np.zeros(n, dtype=int)
        for i, current in enumerate(relatives.columns):
            dx = current_variance[current].to_numpy()
            for j, old in enumerate(previous.columns):
                dy = previous_variance[old].to_numpy()
                covariance = ((relatives[current] * previous[old]).rolling(window).mean()
                              - current_mean[current] * previous_mean[old]).to_numpy()
                defined = np.isfinite(dx) & np.isfinite(dy) & (dx > 0.) & (dy > 0.)
                nonpositive += (np.isfinite(dx) & np.isfinite(dy) & ((dx <= 0.) | (dy <= 0.)))
                np.divide(covariance, np.sqrt(dx * dy), out=correlations[:, i, j], where=defined)
    return correlations, current_mean.to_numpy(), nonpositive


def _claim_transfer(weights, matrix, means):
    """One simultaneous source transfer, including conditional auto bonuses."""
    if np.isinf(matrix).any():
        raise ValueError('UNKNOWN_ANTICOR_INFINITE_CORRELATION')
    m = len(weights)
    claims = np.zeros((m, m))
    for i in range(m):
        for j in range(m):
            if i == j or not (means[i] > means[j] and matrix[i, j] > 0.):
                continue
            claims[i, j] = matrix[i, j]
            # NaN < 0 is false: an undefined diagonal removes only its bonus,
            # not a valid off-diagonal claim from the same donor or recipient.
            if matrix[i, i] < 0.:
                claims[i, j] += abs(matrix[i, i])
            if matrix[j, j] < 0.:
                claims[i, j] += abs(matrix[j, j])
    if not np.isfinite(claims).all():
        raise ValueError('UNKNOWN_ANTICOR_UNREPRESENTABLE_CLAIM')
    transfer = np.zeros((m, m))
    for i in range(m):
        total = sum(claims[i, :])
        if not math.isfinite(float(total)):
            raise ValueError('UNKNOWN_ANTICOR_UNREPRESENTABLE_TRANSFER')
        if total != 0.:
            transfer[i, :] = weights[i] * claims[i, :] / total
    # Keep the source vector operation and its ordering; never clip a small
    # negative or normalize mass back to one.
    result = weights + np.sum(transfer, axis=0) - np.sum(transfer, axis=1)
    return result, claims, transfer


def _json_numbers(values):
    array = np.asarray(values)
    if array.ndim == 1:
        return [float(x) if math.isfinite(float(x)) else None for x in array]
    return [_json_numbers(row) for row in array]


def anticorrelation_allocation(relatives, *, window=30):
    """Return raw next-session weights and diagnostics after the final row.

    Input is an ordered naive daily ratio DataFrame on the caller's complete
    session calendar. Uniform weight-only replay starts afresh for this fixed
    set of columns. Each pair of adjacent ``window`` blocks uses source rolling
    population moments and simultaneous claims/transfers, without price drift.
    An old incomplete full matrix retains weights for that date; dates are not
    compressed. A mature final incomplete matrix is UNKNOWN, never uniform.
    Short input with fewer than ``2*window`` rows is source-style warmup only.

    Unlike source ``weights(X)[-1]`` (the weight entering the last row), this
    function applies the last observed update and returns the next-day target.
    It calculates no portfolio growth, capital, cash or account NAV.
    """
    window = _window(window)
    if (not isinstance(relatives, pd.DataFrame) or relatives.shape[1] < 1
            or not relatives.columns.is_unique
            or not isinstance(relatives.index, pd.DatetimeIndex)
            or relatives.index.tz is not None or relatives.index.hasnans
            or not relatives.index.is_unique or not relatives.index.is_monotonic_increasing
            or not relatives.index.equals(relatives.index.normalize())):
        raise ValueError('Ordered naive daily Anticor ratio frame with unique assets required')
    values = relatives.to_numpy(dtype=float)
    valid = np.isfinite(values) & (values > 0.)
    n, m = values.shape
    weights = np.full(m, 1. / m)
    diagnostic = dict(method='single_expert_Anticor', window=window,
        history_rows=n, assets=m, warmup=n < 2 * window,
        uniform_initial_weights=True, price_drift=False, account_NAV_computed=False,
        complete_window_steps=0, incomplete_window_steps=0, transfer_steps=0,
        positive_claims=0, nonpositive_variance_pairs=0, undefined_correlation_pairs=0,
        maximum_mass_error=abs(float(weights.sum()) - 1.), minimum_intermediate_weight=float(weights.min()),
        last_update_date=None, terminal_next_day_update_applied=False)
    if n < 2 * window:
        diagnostic.update(status='warmup_uniform', sum_weights=float(weights.sum()),
                          minimum_weight=float(weights.min()))
        return pd.Series(weights, index=relatives.columns, name='weight'), diagnostic
    if not valid[-2 * window:].all():
        raise ValueError('UNKNOWN_ANTICOR_CURRENT_PATTERN:complete final two-window matrix required')
    # Invalid old ratios remain NaN on their original rows. They invalidate the
    # whole paired window for a transfer, not merely that asset's comparisons.
    observed = relatives.astype(float).where(valid)
    matrices, means, nonpositive = _population_correlations(observed, window)
    complete = (pd.Series(valid.all(axis=1)).rolling(2 * window).sum()
                .eq(2 * window).to_numpy())
    for t in range(2 * window - 1, n):
        if not complete[t]:
            diagnostic['incomplete_window_steps'] += 1
            continue
        matrix = matrices[t]
        weights_before = weights.copy()
        weights, claims, transfer = _claim_transfer(weights, matrix, means[t])
        mass_error = abs(float(weights.sum()) - 1.)
        minimum = float(weights.min())
        if (not np.isfinite(weights).all() or minimum < -_INTERMEDIATE_NEGATIVE_TOLERANCE
                or not math.isfinite(mass_error) or mass_error > _MASS_TOLERANCE):
            raise ValueError('UNKNOWN_ANTICOR_WEIGHT_FEASIBILITY')
        diagnostic['complete_window_steps'] += 1
        diagnostic['incomplete_window_steps'] += 0
        diagnostic['transfer_steps'] += int(bool(np.any(transfer != 0.)))
        diagnostic['positive_claims'] += int((claims > 0.).sum())
        diagnostic['nonpositive_variance_pairs'] += int(nonpositive[t])
        diagnostic['undefined_correlation_pairs'] += int(np.isnan(matrix).sum())
        diagnostic['maximum_mass_error'] = max(diagnostic['maximum_mass_error'], mass_error)
        diagnostic['minimum_intermediate_weight'] = min(diagnostic['minimum_intermediate_weight'], minimum)
        diagnostic['last_update_date'] = relatives.index[t].date().isoformat()
        if t == n - 1:
            diagnostic.update(terminal_next_day_update_applied=True,
                final_window_start=relatives.index[t - 2 * window + 1].date().isoformat(),
                final_means=_json_numbers(means[t]), final_correlations=_json_numbers(matrix),
                final_claims=_json_numbers(claims), final_transfers=_json_numbers(transfer),
                final_weights_before_update=_json_numbers(weights_before))
    if (weights < 0.).any():
        raise ValueError('UNKNOWN_ANTICOR_NEGATIVE_TERMINAL_WEIGHT')
    diagnostic.update(status='allocated', sum_weights=float(weights.sum()),
                      minimum_weight=float(weights.min()))
    return pd.Series(weights, index=relatives.columns, name='weight'), diagnostic
