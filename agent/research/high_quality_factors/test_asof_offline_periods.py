"""Hand-calculated return boundaries for the conditional offline review."""
import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.asof_offline_reaudit import _check_period, _checked_period_return


def test_year_and_oos_use_preceding_session_and_zero_anchor_is_unknown():
    dates = pd.DatetimeIndex(['2021-12-31 16:00', '2022-01-03 16:00',
                              '2022-12-30 16:00', '2023-12-29 16:00',
                              '2024-12-31 16:00'], tz='America/New_York')
    daily = pd.DataFrame({'nav': [100., 110., 120., 0., 0.]}, index=dates)
    year = dates.year
    assert _checked_period_return(daily, year == 2022) == pytest.approx(.2)
    assert _checked_period_return(daily, year == 2023) == -1.
    assert _checked_period_return(daily, year == 2024) is None
    assert _checked_period_return(daily, (year >= 2022) & (year <= 2024)) == -1.
    # If the independently recomputed path cannot establish its annual
    # diagnostics, a numerically available return is not promoted.
    assert _checked_period_return(daily, year == 2022, available=False) is None


def test_missing_anchor_and_unrepresentable_return_stay_unknown():
    dates = pd.DatetimeIndex(['2021-12-31 16:00', '2022-01-03 16:00'],
                             tz='America/New_York')
    daily = pd.DataFrame({'nav': [1e-308, 1e308]}, index=dates)
    assert _checked_period_return(daily, np.array([True, False])) is None
    assert _checked_period_return(daily, np.array([False, True])) is None


def test_period_checks_individual_returns_and_all_differences():
    values = [.2, .1, .3, .15]
    result = {'net_candidate': .2, 'net_benchmark': .1,
              'zero_fee_candidate': .3, 'zero_fee_benchmark': .15,
              'net_excess': .2 - .1, 'zero_fee_excess': .3 - .15,
              'candidate_zero_minus_net': .3 - .2,
              'benchmark_zero_minus_net': .15 - .1, 'status': 'AVAILABLE'}
    _check_period(result, values, 'hand calculation')
    result['net_candidate'] = .4
    with pytest.raises(ValueError, match='hand calculation mismatch'):
        _check_period(result, values, 'hand calculation')
