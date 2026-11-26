"""Mature PAMR arithmetic, source cap, funding labels and causal input support."""
import numpy as np
import pandas as pd
import pytest
from src.quantlib.online_allocation import passive_aggressive_reversion
from backtest.loaders.online_allocation_inputs import price_relative_window


def test_two_asset_analytic_source_update_and_projection_constraint():
    x = pd.Series({'A': 1.2, 'B': .8})
    b = pd.Series({'B': .5, 'A': .5})
    weights, diagnostics = passive_aggressive_reversion(x, b, epsilon=.9)
    np.testing.assert_allclose(weights, [.25, .75], atol=1e-14)
    weights, diagnostics = passive_aggressive_reversion(x, b)
    np.testing.assert_array_equal(weights, [0., 1.])
    assert not diagnostics['epsilon_constraint_after_projection_met']


def test_source_cap_constant_returns_and_zero_loss():
    b = pd.Series({'A': .2, 'B': .8})
    weights, diagnostics = passive_aggressive_reversion(pd.Series({'A': 1., 'B': 1.}), b)
    np.testing.assert_allclose(weights, b, atol=1e-15)
    assert diagnostics['step_size'] == 100000
    x = pd.Series({'A': 1.00000001, 'B': .99999999})
    _, diagnostics = passive_aggressive_reversion(x, b)
    assert diagnostics['step_size'] == 100000
    weights, diagnostics = passive_aggressive_reversion(pd.Series({'A': 1.2, 'B': .8}), b, epsilon=2.)
    np.testing.assert_allclose(weights, b, atol=1e-15)
    assert diagnostics['step_size'] == 0


@pytest.mark.parametrize('problem', ['negative_relative', 'nan', 'infinity', 'negative_weight', 'mass', 'labels', 'epsilon', 'bool_epsilon'])
def test_invalid_source_inputs_remain_unknown(problem):
    x, b = pd.Series({'A': 1.2, 'B': .8}), pd.Series({'A': .5, 'B': .5})
    eps = .5
    if problem == 'negative_relative': x['A'] = -1
    elif problem == 'nan': x['A'] = np.nan
    elif problem == 'infinity': x['A'] = np.inf
    elif problem == 'negative_weight': b[:] = [-.1, 1.1]
    elif problem == 'mass': b[:] = [.1, .1]
    elif problem == 'labels': b.index = ['A', 'C']
    elif problem == 'epsilon': eps = -.1
    else: eps = True
    with pytest.raises(ValueError): passive_aggressive_reversion(x, b, epsilon=eps)


def test_selected_price_relative_clock_and_future_prefix():
    days = pd.bdate_range('2024-01-02', periods=12)
    prices = pd.DataFrame({'A': np.arange(12) + 100., 'B': np.arange(12) + 50.}, index=days)
    events = prices * 0 == 1
    expected = prices.loc[days[6]:days[7], ['A', 'B']]
    actual = price_relative_window(prices, events, ['B', 'A'], as_of=days[7])
    pd.testing.assert_frame_equal(actual, expected, check_exact=True)
    future = prices.copy()
    future.loc[future.index > days[7]] *= 17
    pd.testing.assert_frame_equal(actual, price_relative_window(future, events, ['A', 'B'], as_of=days[7]), check_exact=True)
    pd.testing.assert_frame_equal(actual, price_relative_window(prices.loc[:days[7]], events.loc[:days[7]], ['A', 'B'], as_of=days[7]), check_exact=True)


@pytest.mark.parametrize('problem', ['missing', 'nonpositive', 'boundary', 'only_one'])
def test_relative_window_does_not_impute(problem):
    days = pd.bdate_range('2024-01-02', periods=3)
    prices = pd.DataFrame(100., index=days, columns=['A'])
    events = prices * 0 == 1
    end = days[-1]
    if problem == 'missing': prices.iloc[-2, 0] = np.nan
    elif problem == 'nonpositive': prices.iloc[-2, 0] = 0
    elif problem == 'boundary': events.iloc[-2, 0] = True
    else: end = days[0]
    with pytest.raises(ValueError): price_relative_window(prices, events, ['A'], as_of=end)
