import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.bensdorp_mrl_inputs import bensdorp_mrl_inputs


def inputs():
    index = xcals.get_calendar("XNYS").sessions_in_range("2022-01-03", "2023-12-29")
    close = pd.DataFrame({"X.US": 100. + .2 * np.arange(len(index)) + 3. * np.sin(np.arange(len(index)) / 3)}, index=index)
    ohlc = dict(open=close.copy(), high=close + 4., low=close - 4., close=close.copy())
    return ohlc, close, pd.DataFrame(False, index=index, columns=close.columns)


def scalar(ohlc, close):
    # Independent scalar recurrence; do not call the native vector routine.
    up = down = plus = minus = adx = 0.
    values = []
    prior = high0 = low0 = None
    ratios = []
    for i, day in enumerate(close.index):
        p = float(close.at[day, "X.US"])
        h, l = float(ohlc["high"].at[day, "X.US"]), float(ohlc["low"].at[day, "X.US"])
        if prior is not None:
            d = p - prior
            up = up / 2 + max(d, 0) / 2
            down = down / 2 + max(-d, 0) / 2
            u, v = max(h - high0, 0), max(low0 - l, 0)
            plus = plus * .75 + (u if u > v else 0) / 4
            minus = minus * .75 + (v if v > u else 0) / 4
            adx = adx * .75 + 25 * abs(plus - minus) / (plus + minus) if plus + minus else 0.
            ratios.append((max(h, prior) - min(l, prior)) / p)
        values.append((100 - 100 / (1 + up / max(down, 1e-10)), adx, sum(ratios[-10:]) / 10 if len(ratios) >= 10 else np.nan))
        prior, high0, low0 = p, h, l
    return np.array(values)


def test_source_adx_rsi_and_mean_of_daily_true_range_ratios():
    ohlc, close, blocked = inputs()
    result = bensdorp_mrl_inputs(ohlc, close, blocked)
    expected = scalar(ohlc, close)
    for i, name in enumerate(["source_rsi3", "source_adx7", "atr_fraction10"]):
        np.testing.assert_allclose(result[name].iloc[150:, 0], expected[150:, i], atol=1e-12, rtol=1e-12)
    old_wrong = pd.Series(8., index=close.index).rolling(10).mean() / close["X.US"]
    assert not np.allclose(old_wrong.iloc[150:], result["atr_fraction10"].iloc[150:, 0], atol=1e-8)


def test_future_bars_cannot_change_past_inputs():
    ohlc, close, blocked = inputs()
    original = bensdorp_mrl_inputs(ohlc, close, blocked)
    cutoff = close.index[250]
    altered = {k: f.copy() for k, f in ohlc.items()}
    changed = close.copy(); changed.loc[changed.index > cutoff] *= 9
    for frame in altered.values(): frame.loc[frame.index > cutoff] *= 9
    later = bensdorp_mrl_inputs(altered, changed, blocked)
    for key in original:
        pd.testing.assert_frame_equal(original[key].loc[:cutoff], later[key].loc[:cutoff], check_exact=True)


@pytest.mark.parametrize("kind", ["gap", "event", "bad_ohlc"])
def test_support_restarts_and_does_not_bridge_missing_or_nonordinary_bars(kind):
    ohlc, close, blocked = inputs()
    day = close.index[200]
    if kind == "gap": close.loc[day] = np.nan
    elif kind == "event": blocked.loc[day] = True
    else: ohlc["high"].loc[day] = 1.
    result = bensdorp_mrl_inputs(ohlc, close, blocked)
    start = 200 if kind == "event" else 201
    assert not result["known"].iloc[start:start + 150, 0].any()
    assert result["known"].iloc[start + 150, 0]


def test_flat_source_nan_ema_rule_and_unknown_are_distinct():
    ohlc, close, blocked = inputs()
    close[:] = 100.
    for frame in ohlc.values(): frame[:] = 100.
    result = bensdorp_mrl_inputs(ohlc, close, blocked)
    assert result["known"].iloc[150:, 0].all()
    assert result["source_adx7"].iloc[150:, 0].eq(0).all()
    assert not result["entry"].to_numpy().any()
    assert result["entry_limit"].isna().all().all()


def test_misaligned_unknown_events_calendar_and_nominal_price_guard():
    ohlc, close, blocked = inputs()
    with pytest.raises(ValueError): bensdorp_mrl_inputs(ohlc, close, blocked.iloc[1:])
    unknown = blocked.astype(object); unknown.iloc[200, 0] = None
    with pytest.raises(ValueError): bensdorp_mrl_inputs(ohlc, close, unknown)
    for frame in ohlc.values(): frame /= 100.
    result = bensdorp_mrl_inputs(ohlc, close, blocked)
    assert not result["known"].to_numpy().any()
