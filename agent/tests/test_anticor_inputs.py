"""Synthetic complete-XNYS support, event adjacency and causal-cutoff checks."""
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.anticor_inputs import anticorrelation_relative_history as history
from src.quantlib.anticor_allocation import anticorrelation_allocation


def fixture():
    cal = xcals.get_calendar('XNYS', start='2023-12-01', end='2024-12-31')
    days = cal.sessions_in_range('2024-01-02', '2024-09-30')
    prices = pd.DataFrame({'B.US': np.arange(len(days)) + 50.,
                           'A.US': np.arange(len(days)) + 100.}, index=days)
    return prices, pd.DataFrame(False, index=days, columns=prices.columns)


def test_complete_calendar_sorted_names_raw_ratios_and_first_unknown():
    prices, events = fixture()
    result = history(prices, events, ['B.US', 'A.US'], '2024-08-30')
    assert list(result.columns) == ['A.US', 'B.US']
    assert result.index.equals(prices.loc[:'2024-08-30'].index)
    assert result.iloc[0].isna().all()
    expected = prices.loc[:'2024-08-30', result.columns].div(prices.loc[:'2024-08-30', result.columns].shift())
    pd.testing.assert_frame_equal(result, expected, check_exact=True)
    assert np.isfinite(result.iloc[-60:]).all().all()


@pytest.mark.parametrize('bad', [np.nan, np.inf, -np.inf, 0., -1.])
def test_old_bad_price_masks_both_adjacent_ratios_without_bridging(bad):
    prices, events = fixture()
    prices.iloc[8, 1] = bad
    result = history(prices, events, ['A.US', 'B.US'], '2024-08-30')
    assert result.iloc[8:10, 0].isna().all()
    assert result.iloc[10, 0] == prices.iloc[10, 1] / prices.iloc[9, 1]
    assert np.isfinite(result.iloc[8, 1]) and result.index[8] == prices.index[8]


def test_known_event_masks_only_its_session_ratio():
    prices, events = fixture()
    events.iloc[8, 1] = True
    result = history(prices, events, ['A.US'], '2024-08-30')
    assert np.isnan(result.iloc[8, 0])
    assert result.iloc[9, 0] == prices.iloc[9, 1] / prices.iloc[8, 1]


@pytest.mark.parametrize('problem', ['unknown', 'event', 'nonpositive', 'exact60closes'])
def test_final_sixty_requires_sixtyone_actual_closes_and_no_rescue(problem):
    prices, events = fixture()
    if problem == 'unknown': prices.iloc[-59, 1] = np.nan
    elif problem == 'event': events.iloc[-60, 1] = True
    elif problem == 'nonpositive': prices.iloc[-1, 1] = 0.
    else: prices, events = prices.iloc[:60], events.iloc[:60]
    with pytest.raises(ValueError, match='UNKNOWN_ANTICOR_CURRENT_PATTERN|SHORT_HISTORY'):
        history(prices, events, ['A.US'], prices.index[-1])


def test_exact_sixtyone_actual_closes_are_enough():
    prices, events = fixture()
    result = history(prices.iloc[:61], events.iloc[:61], ['A.US'], prices.index[60])
    assert len(result) == 61 and result.iloc[0].isna().all()
    assert np.isfinite(result.iloc[-60:]).all().all()
    weights, diagnostic = anticorrelation_allocation(result)
    assert weights.to_dict() == {'A.US': 1.}
    assert diagnostic['incomplete_window_steps'] == 1
    assert diagnostic['complete_window_steps'] == 1


def test_real_calendar_cutoff_truncation_future_changes_and_good_friday():
    prices, events = fixture()
    cutoff = '2024-08-30'
    expected = history(prices, events, ['A.US', 'B.US'], cutoff)
    changed, changed_events = prices.copy(), events.copy()
    changed.loc[changed.index > cutoff] = np.nan
    changed_events.loc[changed_events.index > cutoff] = True
    actual = history(changed, changed_events, ['B.US', 'A.US'], cutoff)
    truncated = history(prices.loc[:cutoff], events.loc[:cutoff], ['A.US', 'B.US'], cutoff)
    pd.testing.assert_frame_equal(expected, actual, check_exact=True)
    pd.testing.assert_frame_equal(expected, truncated, check_exact=True)
    # Small synthetic window makes this March boundary mature; caller owns the
    # monthly schedule, while the loader owns exact observed XNYS dates.
    assert history(prices, events, ['A.US'], '2024-03-28', window=2).index[-1] == pd.Timestamp('2024-03-28')
    with pytest.raises(ValueError, match='decision session'):
        history(prices, events, ['A.US'], '2024-03-29', window=2)


@pytest.mark.parametrize('as_of', ['2024-03-29', '2024-08-30 09:30', '2024-08-30T00:00:00+00:00', '2025-01-02', pd.NaT])
def test_asof_must_be_actual_naive_midnight(as_of):
    prices, events = fixture()
    with pytest.raises(ValueError, match='decision session'):
        history(prices, events, ['A.US'], as_of)


@pytest.mark.parametrize('problem', ['different_rows', 'different_columns', 'duplicate_rows',
    'duplicate_columns', 'reverse', 'missing_session', 'integer_flags', 'unknown_flags'])
def test_full_axis_and_boolean_knowledge_are_strict(problem):
    prices, events = fixture()
    if problem == 'different_rows': events = events.iloc[1:]
    elif problem == 'different_columns': events = events[events.columns[::-1]]
    elif problem == 'duplicate_rows':
        prices = pd.concat([prices.iloc[:1], prices]); events = pd.concat([events.iloc[:1], events])
    elif problem == 'duplicate_columns': prices.columns = ['A.US', 'A.US']; events.columns = prices.columns
    elif problem == 'reverse': prices, events = prices.iloc[::-1], events.iloc[::-1]
    elif problem == 'missing_session': prices, events = prices.drop(prices.index[8]), events.drop(events.index[8])
    elif problem == 'integer_flags': events = events.astype(int)
    else: events = events.astype('boolean'); events.iloc[8, 1] = pd.NA
    with pytest.raises(ValueError):
        history(prices, events, ['A.US'], '2024-08-30')


@pytest.mark.parametrize('symbols', [[], ['A.US', 'A.US'], ['missing'], 'A.US', None])
def test_selected_asset_names_must_be_distinct_present_labels(symbols):
    prices, events = fixture()
    with pytest.raises(ValueError, match='asset labels'):
        history(prices, events, symbols, '2024-08-30')


@pytest.mark.parametrize('window', [True, 1, 2., '30', None])
def test_invalid_window_contract(window):
    prices, events = fixture()
    with pytest.raises(ValueError, match='integer window'):
        history(prices, events, ['A.US'], '2024-08-30', window=window)
