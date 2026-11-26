"""Independent numerical, boundary, state and causal-prefix fixtures."""
from fractions import Fraction

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from src.quantlib.ibs_cutler import ibs_cutler_inputs


def inputs(closes, *, columns=None):
    values = np.asarray(closes, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    dates = xcals.get_calendar('XNYS').sessions_in_range('2024-01-02', '2024-12-31')[:len(values)]
    close = pd.DataFrame(values, index=dates, columns=columns or list('ABCD')[:values.shape[1]])
    ohlc = dict(open=close.copy(), high=close + 1., low=close - 1., close=close.copy())
    blocked = pd.DataFrame(False, index=dates, columns=close.columns)
    return ohlc, close.copy(), blocked


def run(closes):
    return ibs_cutler_inputs(*inputs(closes))


def test_golden_simple_three_delta_rsi_and_exact_axes():
    # Independent rational results: 1/(10+9+1), 6/(9+1+5), 6/(1+5+2).
    source = inputs([100, 90, 81, 82, 87, 85])
    actual = ibs_cutler_inputs(*source)
    golden = [Fraction(5), Fraction(40), Fraction(75)]
    assert actual['rsi'].iloc[:3].isna().all().all()
    assert actual['rsi'].iloc[3:, 0].tolist() == [float(value) for value in golden]
    assert actual['latch'].iloc[3:, 0].tolist() == [1., 1., 0.]
    assert actual['active'].iloc[3:, 0].tolist() == [1., 1., 0.]
    assert actual['ibs'].iloc[:, 0].tolist() == [.5] * 6
    for frame in actual.values():
        assert frame.index.equals(source[1].index)
        assert frame.columns.equals(source[1].columns)
    assert actual['known'].iloc[:, 0].tolist() == [False, False, False, True, True, True]
    assert actual['known'].dtypes.tolist() == [bool]


@pytest.mark.parametrize('closes, expected', [
    ([100, 96, 91, 92], 10.),  # exact entry boundary does not initialize latch
    ([100, 97, 94, 98], 40.),  # exact exit boundary retains unknown
])
def test_initial_inclusive_middle_does_not_invent_a_flat_state(closes, expected):
    result = run(closes)
    assert result['rsi'].iloc[-1, 0] == expected
    assert np.isnan(result['latch'].iloc[-1, 0])
    assert np.isnan(result['active'].iloc[-1, 0])
    assert not result['known'].iloc[-1, 0]


def test_strict_entry_and_exit_boundaries_keep_the_resolved_latch():
    result = run([100, 90, 81, 82, 87, 85])
    assert result['rsi'].iloc[3, 0] < 10.
    assert result['latch'].iloc[4, 0] == 1.  # RSI == 40 is not an exit
    assert result['latch'].iloc[5, 0] == 0.  # RSI > 40 clears
    # Resolve flat first, then hit RSI exactly 10: no new entry.
    other = run([100, 110, 106, 101, 102])
    assert other['latch'].iloc[3:, 0].tolist() == [0., 0.]
    assert other['rsi'].iloc[-1, 0] == 10.


@pytest.mark.parametrize('closes, expected_rsi, expected_latch', [
    ([100, 100, 100, 100], 100., 0.),
    ([100, 101, 102, 103], 100., 0.),
    ([100, 99, 98, 97], 0., 1.),
])
def test_zero_loss_and_zero_gain_conventions(closes, expected_rsi, expected_latch):
    result = run(closes)
    assert result['rsi'].iloc[-1, 0] == expected_rsi
    assert result['latch'].iloc[-1, 0] == expected_latch


def test_ibs_daily_filter_does_not_clear_independent_rsi_latch():
    ohlc, price, blocked = inputs([100, 90, 81, 82, 81, 80])
    ohlc['low'].iloc[3, 0] = 79.  # IBS 3/4 > .5, while RSI latch enters
    ohlc['high'].iloc[3, 0] = 83.
    result = ibs_cutler_inputs(ohlc, price, blocked)
    assert result['ibs'].iloc[3:, 0].tolist() == [.75, .5, .5]
    assert result['latch'].iloc[3:, 0].tolist() == [1., 1., 1.]
    assert result['active'].iloc[3:, 0].tolist() == [0., 1., 1.]


def test_legal_zero_range_bar_keeps_rsi_history_but_not_ibs_exposure():
    ohlc, price, blocked = inputs([100, 90, 81, 82, 81])
    for frame in ohlc.values():
        frame.iloc[3, 0] = 82.
    result = ibs_cutler_inputs(ohlc, price, blocked)
    assert result['rsi'].iloc[3, 0] == 5.
    assert result['latch'].iloc[3, 0] == 1.
    assert np.isnan(result['ibs'].iloc[3, 0])
    assert np.isnan(result['active'].iloc[3, 0])
    assert not result['known'].iloc[3, 0]
    assert result['active'].iloc[4, 0] == 1.


@pytest.mark.parametrize('problem', ['missing_price', 'missing_ohlc', 'inconsistent', 'blocked'])
def test_invalid_or_blocked_row_restarts_with_four_subsequent_closes(problem):
    ohlc, price, blocked = inputs([100, 90, 81, 82, 81, 80, 79, 78, 77])
    if problem == 'missing_price':
        price.iloc[4, 0] = np.nan
    elif problem == 'missing_ohlc':
        ohlc['open'].iloc[4, 0] = np.nan
    elif problem == 'inconsistent':
        ohlc['high'].iloc[4, 0] = 70.
    else:
        blocked.iloc[4, 0] = True
    result = ibs_cutler_inputs(ohlc, price, blocked)
    for name in ('rsi', 'latch', 'active'):
        assert result[name].iloc[4:8, 0].isna().all()
    assert not result['known'].iloc[4:8, 0].any()
    assert result['rsi'].iloc[8, 0] == 0.
    assert result['active'].iloc[8, 0] == 1.
    assert np.isnan(result['ibs'].iloc[4, 0])


def test_nominal_split_reexpression_and_stock_specific_units_preserve_states():
    ohlc, price, blocked = inputs([[100, 200], [90, 180], [81, 162], [82, 164], [87, 174], [85, 170]])
    original = ibs_cutler_inputs(ohlc, price, blocked)
    split = {name: frame.copy() for name, frame in ohlc.items()}
    for frame in split.values():
        frame.iloc[2:, 0] /= 2.
        frame.iloc[:, 1] *= 5.
    actual = ibs_cutler_inputs(split, price, blocked)
    for name in original:
        pd.testing.assert_frame_equal(actual[name], original[name], check_exact=True)


def test_future_values_gaps_and_events_cannot_change_a_real_short_prefix():
    ohlc, price, blocked = inputs([100, 90, 81, 82, 87, 85, 84, 83, 82, 81, 80])
    complete = ibs_cutler_inputs(ohlc, price, blocked)
    cut = 6
    prefix = ibs_cutler_inputs({k: v.iloc[:cut].copy() for k, v in ohlc.items()},
                              price.iloc[:cut].copy(), blocked.iloc[:cut].copy())
    for frame in ohlc.values():
        frame.iloc[cut:] *= 13.
        frame.iloc[cut + 1] = np.nan
    price.iloc[cut:] *= 13.
    blocked.iloc[cut + 2] = True
    changed = ibs_cutler_inputs(ohlc, price, blocked)
    for name in complete:
        pd.testing.assert_frame_equal(complete[name].iloc[:cut], prefix[name], check_exact=True)
        pd.testing.assert_frame_equal(complete[name].iloc[:cut], changed[name].iloc[:cut], check_exact=True)


def test_bad_axes_compressed_calendar_and_unknown_mask_are_rejected():
    ohlc, price, blocked = inputs([100, 90, 81, 82, 87, 85])
    bad = {k: frame.drop(frame.index[2]) for k, frame in ohlc.items()}
    with pytest.raises(ValueError, match='Exact IBS/Cutler input axes'):
        ibs_cutler_inputs(bad, price, blocked)
    with pytest.raises(ValueError, match='Complete XNYS'):
        ibs_cutler_inputs(bad, price.drop(price.index[2]), blocked.drop(blocked.index[2]))
    with pytest.raises(ValueError, match='Known boolean'):
        ibs_cutler_inputs(ohlc, price, blocked.astype(float))
    nullable = blocked.astype('boolean')
    nullable.iloc[1, 0] = pd.NA
    with pytest.raises(ValueError, match='Known boolean'):
        ibs_cutler_inputs(ohlc, price, nullable)


def test_one_symbol_gap_does_not_reset_another_symbols_state():
    ohlc, price, blocked = inputs([[100, 100], [90, 90], [81, 81], [82, 82], [81, 81], [80, 80]])
    price.iloc[4, 0] = np.nan
    result = ibs_cutler_inputs(ohlc, price, blocked)
    assert result['active'].iloc[4:, 0].isna().all()
    assert result['active'].iloc[4:, 1].tolist() == [1., 1.]
