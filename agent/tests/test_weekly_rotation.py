import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.weekly_rotation_inputs import weekly_rotation_inputs, weekly_wrap_calendar
from src.quantlib.weekly_rotation import weekly_rotation_weights


def test_source_c_keeps_hot_incumbent_and_never_fills_from_rank11():
    ranking = {str(i): float(20 - i) for i in range(12)}
    rsi = {s: 60.0 for s in ranking}
    rsi["1"] = 49.0
    rsi["10"] = 0.0
    weights = weekly_rotation_weights(ranking, rsi, {"0"}, market_allowed=True)
    assert weights == {"0": 0.1, "1": 0.1}
    assert weekly_rotation_weights(ranking, rsi, {"0"}, market_allowed=False) == {}
    assert len(weekly_rotation_weights(ranking, rsi, {}, market_allowed=True, require_entry_dip=False)) == 10


def test_entry_threshold_strict_missing_unknown_held_and_short_list_cash():
    ranking = {"a": 2.0, "b": 1.0, "c": float("nan")}
    assert weekly_rotation_weights(ranking, {"a": 50.0}, {"b"}, market_allowed=True) == {"b": 0.1}
    with pytest.raises(ValueError):
        weekly_rotation_weights(ranking, {}, {}, market_allowed=None)


def test_holiday_wrap_uses_thursday_before_good_friday_and_tuesday_after_mlk():
    grid = xcals.get_calendar("XNYS").sessions_in_range("2024-01-11", "2024-04-02")
    result = weekly_wrap_calendar(grid, "2024-01-11", "2024-04-02")
    mapping = dict(zip(result["executions"], result["decisions"], strict=True))
    assert mapping["2024-01-16"] == "2024-01-12"
    assert mapping["2024-04-01"] == "2024-03-28"
    assert "2024-03-29" not in mapping


def test_source_math_scalar_gaps_nonordinary_and_future_invariance():
    grid = xcals.get_calendar("XNYS").sessions_in_range("2022-01-03", "2024-01-31")
    values = 100.0 + np.sin(np.arange(len(grid))) + np.arange(len(grid)) * 0.03
    price = pd.DataFrame({"a": values, "b": values}, index=grid)
    blocked = price.astype(bool) * False
    price.iloc[220, 0] = np.nan
    blocked.iloc[230, 1] = True
    spy = pd.Series(values, index=grid)
    result = weekly_rotation_inputs(price, price, blocked, spy)
    up = down = 0.0
    previous = None
    count = 0
    for i, p in enumerate(price.a):
        if not np.isfinite(p):
            previous = None
            count = 0
            continue
        if previous is None:
            up = down = 0.0
            count = 1
        else:
            delta = p - previous
            up = 0.5 * max(delta, 0) + 0.5 * up
            down = 0.5 * max(-delta, 0) + 0.5 * down
            count += 1
        if count >= 201:
            assert result["source_rsi3"].iloc[i, 0] == pytest.approx(100.0 - 100.0 / (1.0 + up / max(1e-10, down)))
            assert result["momentum200"].iloc[i, 0] == pytest.approx(np.log(p / price.a.iloc[i - 200]) / 200.0)
        else:
            assert np.isnan(result["source_rsi3"].iloc[i, 0])
        previous = p
    assert np.isnan(result["momentum200"].iloc[429, 1])
    assert np.isfinite(result["momentum200"].iloc[430, 1])
    cutoff = grid[450]
    changed = price.copy()
    changed.loc[changed.index > cutoff] *= 90
    other = weekly_rotation_inputs(changed, changed, blocked, spy)
    for key in result:
        check = pd.testing.assert_series_equal if isinstance(result[key], pd.Series) else pd.testing.assert_frame_equal
        check(result[key].loc[:cutoff], other[key].loc[:cutoff], check_exact=True)
