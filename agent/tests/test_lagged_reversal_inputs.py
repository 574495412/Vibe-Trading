"""Calendar endpoints, unknowns, source sign and native future isolation."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.lagged_reversal_inputs import medium_run_reversal_inputs
from src.factors.registry import Registry


def fields():
    dates = pd.to_datetime(['2024-03-28', '2024-04-30'])
    panel = {'close': pd.DataFrame(100., index=dates, columns=list('abc')),
             'selection_eligible': pd.DataFrame(True, index=dates, columns=list('abc'))}
    for lag in range(13, 19):
        panel[f'reversal_month_lag{lag}'] = pd.DataFrame(lag / 1000., index=dates, columns=list('abc'))
    return panel


def test_exact_six_lags_sign_and_no_current_return():
    panel = fields()
    result = Registry().compute('core_medium_run_reversal_18_13', panel)
    expected = -(np.prod([1 + lag / 1000. for lag in range(13, 19)]) - 1)
    np.testing.assert_allclose(result, expected, rtol=1e-14)


@pytest.mark.parametrize('value', [np.nan, np.inf, -1., -1.1])
def test_unknown_invalid_return_never_zero(value):
    panel = fields()
    panel['reversal_month_lag15'].iloc[0, 0] = value
    result = Registry().compute('core_medium_run_reversal_18_13', panel)
    assert pd.isna(result.iloc[0, 0])
    assert pd.notna(result.iloc[0, 1])


def test_eligibility_and_future_input_prefix():
    panel = fields()
    panel['selection_eligible'].iloc[0, 0] = False
    registry = Registry()
    expected = registry.compute('core_medium_run_reversal_18_13', panel).iloc[:1]
    assert pd.isna(expected.iloc[0, 0])
    changed = {key: frame.copy() for key, frame in panel.items()}
    for key in changed:
        if key.startswith('reversal_'):
            changed[key].iloc[1:] += 5
    pd.testing.assert_frame_equal(expected, registry.compute('core_medium_run_reversal_18_13', changed).iloc[:1], check_exact=True)


def fixture():
    cal = xcals.get_calendar('XNYS', start='2019-12-01', end='2025-01-31')
    index = cal.sessions_in_range('2020-01-02', '2024-12-31')
    price = pd.DataFrame({'a': np.exp(np.arange(len(index)) / 10000.)}, index=index)
    blocked = pd.DataFrame(False, index=index, columns=price.columns)
    periods = index.to_period('M')
    decisions = index[~periods.duplicated(keep='last')]
    eligible = pd.DataFrame(True, index=decisions, columns=price.columns)
    return price, blocked, decisions, eligible


def test_actual_calendar_lag_binding_and_boundary_guard():
    price, blocked, dates, eligible = fixture()
    native = medium_run_reversal_inputs(price, blocked, dates, eligible)
    day = dates[-1]
    for lag in range(13, 19):
        assert native['panel'][f'reversal_month_lag{lag}'].at[day, 'a'] == native['monthly_return'].at[day.to_period('M') - lag, 'a']
    event_day = price.index[price.index.to_period('M') == '2022-06'][0]
    blocked.loc[event_day, 'a'] = True
    damaged = medium_run_reversal_inputs(price, blocked, dates, eligible)
    assert not damaged['panel']['selection_eligible'].at[day, 'a']


def test_native_future_perturbation_truncation_and_calendar_gap():
    price, blocked, dates, eligible = fixture()
    end = dates[-5]
    native = medium_run_reversal_inputs(price, blocked, dates, eligible)
    changed = price.copy()
    changed.loc[changed.index > end] *= 7
    a = medium_run_reversal_inputs(changed, blocked, dates, eligible)
    b = medium_run_reversal_inputs(price.loc[:end], blocked.loc[:end], dates[dates <= end], eligible.loc[:end])
    for key in native['panel']:
        pd.testing.assert_frame_equal(native['panel'][key].loc[:end], a['panel'][key].loc[:end], check_exact=True)
        pd.testing.assert_frame_equal(a['panel'][key].loc[:end], b['panel'][key], check_exact=True)
    with pytest.raises(ValueError):
        medium_run_reversal_inputs(price.drop(price.index[10]), blocked.drop(blocked.index[10]), dates, eligible)
