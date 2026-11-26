"""Anticor numerical extension: exact retained donors plus incoming transfers.

The immutable v1 module owns all population statistics and claim arithmetic.
Only its cancellation-prone vector update is replaced by a mathematically
equivalent evaluation. No source weights are clipped, normalized or optimized.
"""
import math

import numpy as np
import pandas as pd

from src.quantlib.anticor_allocation import (
    _INTERMEDIATE_NEGATIVE_TOLERANCE, _MASS_TOLERANCE,
    _claim_transfer, _json_numbers, _population_correlations, _window,
)


def _stable_claim_transfer(weights, matrix, means):
    """Evaluate b_i*(no outgoing claims) + incoming, retaining source flows."""
    _, claims, transfer = _claim_transfer(weights, matrix, means)
    totals = np.array([sum(row) for row in claims])
    retained = np.where(totals > 0., 0., weights)
    return retained + np.sum(transfer, axis=0), claims, transfer


def anticorrelation_stable_allocation(relatives, *, window=30):
    """Same fixed-source Anticor replay with stable donor accounting only.

    Return raw next-session weights and v1-compatible final diagnostics. Each
    call begins uniform, uses all original ordered rows, skips incomplete old
    whole windows and requires a fully known mature terminal window. The final
    as-of update is included. There is no price drift or account/NAV arithmetic.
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
        numeric_extension='stable_retained_plus_incoming',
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
        weights, claims, transfer = _stable_claim_transfer(weights, matrix, means[t])
        mass_error = abs(float(weights.sum()) - 1.)
        minimum = float(weights.min())
        if (not np.isfinite(weights).all() or minimum < -_INTERMEDIATE_NEGATIVE_TOLERANCE
                or not math.isfinite(mass_error) or mass_error > _MASS_TOLERANCE):
            raise ValueError('UNKNOWN_ANTICOR_WEIGHT_FEASIBILITY')
        diagnostic['complete_window_steps'] += 1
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
