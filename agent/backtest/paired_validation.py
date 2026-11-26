"""Paired time-series uncertainty on observed native account returns.

Local validation extension. Resampling estimates statistical uncertainty; it
does not create trades, a hypothetical execution engine, or independent OOS
evidence. Circular blocks retain within-block order and pair alignment.
"""
from __future__ import annotations

from numbers import Integral, Real
import math

import numpy as np
import pandas as pd


def _positive_integer(name, value):
    if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
        raise ValueError(f'{name} must be a positive integer')


def paired_block_bootstrap(candidate: pd.Series, benchmark: pd.Series, *, block_length: int,
                           n_bootstrap: int = 10000, annualization: float = 12.,
                           confidence: float = .95, seed: int = 42,
                           family_sizes: tuple[int, ...] = (1,)) -> dict:
    """Percentile intervals for paired CAGR spread and annualized log excess.

    Both Series contain complete *simple net account returns* on exactly the
    same chronological observations. ``annualization = N / calendar_years``
    reproduces an observed native calendar CAGR difference when observations
    are monthly NAV increments. Missing pairs are rejected, never dropped.

    Each draw concatenates uniformly chosen fixed-length circular blocks and
    truncates to N observations. The identical indices select both paths.
    Family sizes change percentile tails by Bonferroni; these are approximate
    interval sensitivities, not a guarantee after an unknown historical search.
    At least 25 expected draws in each requested tail are required.
    """
    if not isinstance(candidate, pd.Series) or not isinstance(benchmark, pd.Series):
        raise TypeError('candidate and benchmark must be pandas Series')
    if not candidate.index.equals(benchmark.index):
        raise ValueError('Require exactly matching paired observation indices')
    if not candidate.index.is_unique or not candidate.index.is_monotonic_increasing:
        raise ValueError('Require unique chronological observations')
    for name, value in [('block_length', block_length), ('n_bootstrap', n_bootstrap)]:
        _positive_integer(name, value)
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError('seed must be a nonnegative integer')
    if isinstance(annualization, bool) or not isinstance(annualization, Real) or not math.isfinite(annualization) or annualization <= 0:
        raise ValueError('annualization must be finite and positive')
    if isinstance(confidence, bool) or not isinstance(confidence, Real) or not math.isfinite(confidence) or not 0 < confidence < 1:
        raise ValueError('confidence must be in (0,1)')
    if not family_sizes or len(set(family_sizes)) != len(family_sizes):
        raise ValueError('family_sizes must be nonempty and unique')
    for family in family_sizes:
        _positive_integer('family_size', family)
        if n_bootstrap * (1 - confidence) / (2 * family) < 25:
            raise ValueError('Insufficient bootstrap draws for requested family tail resolution')
    a, b = candidate.to_numpy(dtype=float), benchmark.to_numpy(dtype=float)
    if len(a) < max(5, 2 * block_length):
        raise ValueError('Need at least five observations and two complete blocks')
    if not np.isfinite(a).all() or not np.isfinite(b).all() or (a <= -1).any() or (b <= -1).any():
        raise ValueError('Require complete finite simple returns strictly above -1')
    logs_a, logs_b = np.log1p(a), np.log1p(b)
    n = len(a)
    point_a, point_b = np.expm1(annualization * logs_a.mean()), np.expm1(annualization * logs_b.mean())
    blocks = (n + block_length - 1) // block_length
    offsets = np.arange(block_length)
    rng = np.random.default_rng(seed)
    spreads, log_excess = np.empty(n_bootstrap), np.empty(n_bootstrap)
    for begin in range(0, n_bootstrap, 4096):
        size = min(4096, n_bootstrap - begin)
        starts = rng.integers(0, n, size=(size, blocks))
        indices = ((starts[:, :, None] + offsets) % n).reshape(size, -1)[:, :n]
        mu_a, mu_b = logs_a[indices].mean(axis=1), logs_b[indices].mean(axis=1)
        spreads[begin:begin + size] = np.expm1(annualization * mu_a) - np.expm1(annualization * mu_b)
        log_excess[begin:begin + size] = annualization * (mu_a - mu_b)
    intervals = []
    for family in family_sizes:
        tail = (1 - confidence) / (2 * family)
        lower, upper = np.quantile(spreads, [tail, 1 - tail])
        log_lower, log_upper = np.quantile(log_excess, [tail, 1 - tail])
        intervals.append({'family_size': int(family), 'tail_probability': float(tail),
                          'expected_tail_draws': float(n_bootstrap * tail),
                          'cagr_spread_lower': float(lower), 'cagr_spread_upper': float(upper),
                          'annualized_log_excess_lower': float(log_lower), 'annualized_log_excess_upper': float(log_upper),
                          'positive_lower_bound': bool(lower > 0)})
    return {'method': 'paired_circular_block_percentile', 'observations': n, 'block_length': int(block_length),
            'n_bootstrap': int(n_bootstrap), 'seed': int(seed), 'annualization': float(annualization), 'confidence': float(confidence),
            'candidate_cagr': float(point_a), 'benchmark_cagr': float(point_b), 'cagr_spread': float(point_a - point_b),
            'annualized_log_excess': float(annualization * (logs_a.mean() - logs_b.mean())),
            'positive_resample_fraction': float(np.mean(spreads > 0)), 'intervals': intervals,
            'complete_historical_search_correction': False, 'independent_oos': False,
            'interpretation': 'Uncertainty of observed paired account paths; resample fraction is not a p-value or probability of future profit'}
