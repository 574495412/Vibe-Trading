"""EG winner tilt, zero absorption and complete actual calendar-period inputs."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.quantlib.online_allocation import exponentiated_gradient
from backtest.loaders.online_allocation_inputs import monthly_price_relative_window


def test_analytic_winner_tilt_and_eta_zero():
    x = pd.Series({'A': 1.2, 'B': .8})
    b = pd.Series({'B': .5, 'A': .5})
    w, diagnostic = exponentiated_gradient(x, b)
    assert w.A == pytest.approx(1 / (1 + np.exp(-.02)), abs=1e-15)
    assert w.A > .5 and diagnostic['updated_observed_relative'] >= diagnostic['reference_observed_relative']
    neutral, _ = exponentiated_gradient(x, b, eta=0.)
    np.testing.assert_allclose(neutral, [.5, .5], atol=1e-15)


def test_zero_mass_stays_zero_and_constant_returns_keep_actual_reference():
    x = pd.Series({'A': 1., 'B': 1., 'C': 100.})
    b = pd.Series({'A': .2, 'B': .8, 'C': 0.})
    w, diagnostic = exponentiated_gradient(x, b)
    np.testing.assert_allclose(w, b, atol=1e-15)
    assert w.C == 0 and diagnostic['zero_reference_absorbed']
    assert diagnostic['zero_reference_assets'] == 1


@pytest.mark.parametrize('problem', ['negative', 'nan', 'infinity', 'negative_weight', 'mass', 'labels', 'eta', 'bool_eta'])
def test_invalid_inputs_rejected(problem):
    x, b = pd.Series({'A': 1.2, 'B': .8}), pd.Series({'A': .5, 'B': .5})
    eta = .05
    if problem == 'negative': x.A = -1
    elif problem == 'nan': x.A = np.nan
    elif problem == 'infinity': x.A = np.inf
    elif problem == 'negative_weight': b[:] = [-.1, 1.1]
    elif problem == 'mass': b[:] = [.1, .1]
    elif problem == 'labels': b.index = ['A', 'C']
    elif problem == 'eta': eta = -.1
    else: eta = True
    with pytest.raises(ValueError): exponentiated_gradient(x, b, eta=eta)


def fixture():
    cal = xcals.get_calendar('XNYS', start='2023-12-20', end='2024-06-10')
    days = cal.sessions_in_range('2024-01-02', '2024-05-31')
    prices = pd.DataFrame({'A': np.arange(len(days)) + 100., 'B': np.arange(len(days)) + 50.}, index=days)
    return prices, prices * 0 == 1


def test_actual_holiday_month_ends_and_period_accumulation():
    prices, events = fixture()
    w = monthly_price_relative_window(prices, events, ['B', 'A'], as_of='2024-04-30')
    assert w.index[0] == pd.Timestamp('2024-03-28') and w.index[-1] == pd.Timestamp('2024-04-30')
    compounded = (1 + w.pct_change(fill_method=None).iloc[1:]).prod()
    np.testing.assert_allclose(compounded, w.iloc[-1] / w.iloc[0], atol=1e-14)
    with pytest.raises(ValueError): monthly_price_relative_window(prices, events, ['A'], as_of='2024-04-29')


@pytest.mark.parametrize('problem', ['missing_price', 'missing_row', 'nonpositive', 'boundary', 'missing_prior'])
def test_complete_interval_required(problem):
    prices, events = fixture()
    middle = pd.Timestamp('2024-04-15')
    if problem == 'missing_price': prices.loc[middle, 'A'] = np.nan
    elif problem == 'missing_row': prices = prices.drop(middle)
    elif problem == 'nonpositive': prices.loc[middle, 'A'] = 0
    elif problem == 'boundary': events.loc[middle, 'A'] = True
    else: prices = prices.loc['2024-04-01':]
    with pytest.raises(ValueError): monthly_price_relative_window(prices, events, ['A'], as_of='2024-04-30')


def test_actual_future_perturbation_truncation_prefix():
    prices, events = fixture()
    original = monthly_price_relative_window(prices, events, ['A', 'B'], as_of='2024-04-30')
    changed = prices.copy()
    changed.loc['2024-05-01':] *= 17
    later = events.copy()
    later.loc['2024-05-01':] = True
    pd.testing.assert_frame_equal(original, monthly_price_relative_window(changed, later, ['A', 'B'], as_of='2024-04-30'), check_exact=True)
    pd.testing.assert_frame_equal(original, monthly_price_relative_window(prices.loc[:'2024-04-30'], events.loc[:'2024-04-30'], ['A', 'B'], as_of='2024-04-30'), check_exact=True)
