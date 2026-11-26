"""CORN history admission without calendar compression or future observations."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.corn_inputs import correlation_relative_history


def fixture(start='2024-01-02', end='2024-05-31'):
    calendar = xcals.get_calendar('XNYS', start=pd.Timestamp(start)-pd.Timedelta(days=14),
                                 end=pd.Timestamp(end)+pd.Timedelta(days=14))
    days = calendar.sessions_in_range(start, end)
    prices = pd.DataFrame({'B.US': np.arange(len(days))+50.,
                           'A.US': np.arange(len(days))+100.}, index=days)
    return prices, pd.DataFrame(False, index=days, columns=prices.columns)


def test_all_actual_rows_sorted_assets_and_no_synthetic_first_ratio():
    prices, events = fixture(start='2020-01-02')
    result = correlation_relative_history(prices, events, ['B.US', 'A.US'], '2024-04-30')
    assert len(result) > 1000 and result.index.equals(prices.loc[:'2024-04-30'].index)
    assert list(result.columns) == ['A.US', 'B.US']
    assert result.iloc[0].isna().all()
    expected = prices.loc[:'2024-04-30', result.columns].pct_change(fill_method=None)+1.
    pd.testing.assert_frame_equal(result, expected, check_exact=True)


def test_missing_numerator_and_denominator_stay_on_their_original_calendar():
    prices, events = fixture()
    gap = prices.index[8]
    prices.loc[gap, 'A.US'] = np.nan
    result = correlation_relative_history(prices, events, ['A.US', 'B.US'], '2024-04-30')
    assert result.index.equals(prices.loc[:'2024-04-30'].index)
    assert result.loc[prices.index[8:10], 'A.US'].isna().all()
    assert np.isfinite(result.loc[prices.index[10], 'A.US'])
    assert np.isfinite(result.loc[gap, 'B.US'])


@pytest.mark.parametrize('bad', [0., -1., np.inf, -np.inf, np.nan])
def test_nonpositive_or_nonfinite_old_price_masks_both_adjacent_ratios(bad):
    prices, events = fixture()
    prices.iloc[8, 1] = bad
    result = correlation_relative_history(prices, events, ['A.US'], '2024-04-30')
    assert result.iloc[8:10, 0].isna().all()
    assert np.isfinite(result.iloc[10, 0])


def test_known_event_masks_only_its_ratio_and_not_the_next_actual_ratio():
    prices, events = fixture()
    events.iloc[8, 1] = True
    result = correlation_relative_history(prices, events, ['A.US'], '2024-04-30')
    assert np.isnan(result.iloc[8, 0])
    assert result.iloc[9, 0] == prices.iloc[9, 1]/prices.iloc[8, 1]
    assert result.iloc[7, 0] == prices.iloc[7, 1]/prices.iloc[6, 1]


def test_future_values_and_truncation_cannot_change_completed_month_query():
    prices, events = fixture()
    decision = '2024-03-28'  # Actual March month end; Good Friday is not a session.
    expected = correlation_relative_history(prices, events, ['A.US', 'B.US'], decision)
    later_prices, later_events = prices.copy(), events.copy()
    later_prices.loc['2024-04-01':] = np.nan
    later_events.loc['2024-04-01':] = True
    actual = correlation_relative_history(later_prices, later_events, ['B.US', 'A.US'], decision)
    prefix = correlation_relative_history(prices.loc[:decision], events.loc[:decision], ['A.US', 'B.US'], decision)
    pd.testing.assert_frame_equal(expected, actual, check_exact=True)
    pd.testing.assert_frame_equal(expected, prefix, check_exact=True)
    assert expected.index[-1] == pd.Timestamp(decision)
    # An ordinary completed session is valid too; monthly scheduling is owned by the caller.
    assert correlation_relative_history(prices, events, ['A.US'], '2024-04-29').index[-1] == pd.Timestamp('2024-04-29')


@pytest.mark.parametrize('as_of', ['2024-03-29', '2024-04-30 09:30',
    '2024-04-30T00:00:00+00:00', '2025-01-02', pd.NaT])
def test_only_actual_naive_completed_sessions_are_admitted(as_of):
    prices, events = fixture()
    with pytest.raises(ValueError, match='decision session'):
        correlation_relative_history(prices, events, ['A.US'], as_of)


@pytest.mark.parametrize('problem', ['price_nan', 'event', 'nonpositive', 'short'])
def test_current_five_ratio_query_must_be_complete_without_uniform_rescue(problem):
    prices, events = fixture()
    if problem == 'price_nan': prices.iloc[-4, 1] = np.nan
    elif problem == 'event': events.iloc[-3, 1] = True
    elif problem == 'nonpositive': prices.iloc[-1, 1] = 0.
    else: prices, events = prices.iloc[:5], events.iloc[:5]
    with pytest.raises(ValueError, match='CURRENT_PATTERN|Six actual closes'):
        correlation_relative_history(prices, events, ['A.US'], prices.index[-1])


def test_exact_six_actual_closes_are_enough_without_a_synthetic_ratio():
    prices, events = fixture()
    result = correlation_relative_history(prices.iloc[:6], events.iloc[:6], ['A.US'], prices.index[5])
    assert result.shape == (6, 1) and np.isnan(result.iloc[0, 0])
    assert np.isfinite(result.iloc[-5:, 0]).all()


@pytest.mark.parametrize('problem', ['different_rows', 'different_columns', 'duplicate_rows',
    'duplicate_columns', 'reverse', 'missing_session', 'integer_flags', 'unknown_flags'])
def test_strict_axes_full_grid_and_known_boolean_flags(problem):
    prices, events = fixture()
    if problem == 'different_rows': events = events.iloc[1:]
    elif problem == 'different_columns': events = events[events.columns[::-1]]
    elif problem == 'duplicate_rows':
        prices = pd.concat([prices.iloc[:1], prices]); events = pd.concat([events.iloc[:1], events])
    elif problem == 'duplicate_columns':
        prices.columns = ['A.US', 'A.US']; events.columns = prices.columns
    elif problem == 'reverse': prices, events = prices.iloc[::-1], events.iloc[::-1]
    elif problem == 'missing_session':
        prices, events = prices.drop(prices.index[8]), events.drop(events.index[8])
    elif problem == 'integer_flags': events = events.astype(int)
    else:
        events = events.astype('boolean'); events.iloc[8, 1] = pd.NA
    with pytest.raises(ValueError):
        correlation_relative_history(prices, events, ['A.US'], '2024-04-30')


@pytest.mark.parametrize('symbols', [[], ['A.US', 'A.US'], ['missing'], 'A.US', None])
def test_distinct_present_selected_assets_required(symbols):
    prices, events = fixture()
    with pytest.raises(ValueError, match='asset labels'):
        correlation_relative_history(prices, events, symbols, '2024-04-30')
