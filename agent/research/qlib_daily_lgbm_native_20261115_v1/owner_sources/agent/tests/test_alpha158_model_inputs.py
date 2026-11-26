import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.alpha158_model_inputs import monthly_alpha158_inputs
from src.factors.registry import Registry


def fixture():
    cal = xcals.get_calendar("XNYS", start="2024-01-01", end="2024-07-10")
    dates = cal.sessions_in_range("2024-01-02", "2024-06-28")
    time = np.arange(len(dates), dtype=float)[:, None]
    price = pd.DataFrame(30 + time * np.array([[.07, .11, -.03]]) + np.sin(time/4), index=dates, columns=list("ABC"))
    nominal = dict(close=price*2, open=price*1.99, high=price*2.03, low=price*1.96)
    volume = price*100 + np.arange(len(dates))[:, None] % 7
    blocked = pd.DataFrame(False, index=dates, columns=price.columns)
    ends = price.groupby(price.index.to_period("M")).tail(1).index
    eligible = pd.DataFrame(True, index=ends, columns=price.columns)
    return nominal, price, volume, blocked, eligible


def test_all_source_fields_and_explicit_missing_vwap():
    args = fixture()
    registry = Registry()
    result = monthly_alpha158_inputs(*args, registry)
    assert len(result) == 158 and len(registry.list(zoo="qlib158")) == 154
    assert list(result)[:13] == ["KMID", "KLEN", "KMID2", "KUP", "KUP2", "KLOW", "KLOW2", "KSFT", "KSFT2", "OPEN0", "HIGH0", "LOW0", "VWAP0"]
    assert result["VWAP0"].isna().all().all()
    np.testing.assert_allclose(result["OPEN0"], .995)
    np.testing.assert_allclose(result["HIGH0"], 1.015)
    assert result["ROC60"].iloc[0].isna().all()
    assert result["ROC60"].iloc[-1].notna().all()


def test_actual_vwap_only_and_invalid_ohlc_not_inferred():
    args = list(fixture())
    vwap = args[0]["close"].copy()
    result = monthly_alpha158_inputs(*args, Registry(), vwap=vwap)
    np.testing.assert_allclose(result["VWAP0"], 1.)
    args[0]["high"].iloc[-1, 0] = 1
    result = monthly_alpha158_inputs(*args, Registry(), vwap=vwap)
    assert pd.isna(result["HIGH0"].iloc[-1, 0]) and pd.isna(result["KMID"].iloc[-1, 0])


def test_future_price_volume_event_perturbation_and_truncation():
    args = fixture()
    registry = Registry()
    original = monthly_alpha158_inputs(*args, registry)
    cutoff = args[-1].index[3]
    ohlc, price, volume, blocked, eligible = args
    changed = {k:v.copy() for k,v in ohlc.items()}
    for frame in changed.values():
        frame.loc[frame.index > cutoff] *= 11
    p, v, b = price.copy(), volume.copy(), blocked.copy()
    p.loc[p.index > cutoff] *= 7
    v.loc[v.index > cutoff] *= 13
    b.loc[b.index > cutoff] = True
    later = monthly_alpha158_inputs(changed, p, v, b, eligible, registry)
    short = monthly_alpha158_inputs({k:v.loc[:cutoff] for k,v in ohlc.items()}, price.loc[:cutoff], volume.loc[:cutoff], blocked.loc[:cutoff], eligible.loc[:cutoff], registry)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[:cutoff], later[name].loc[:cutoff], check_exact=True)
        pd.testing.assert_frame_equal(original[name].loc[:cutoff], short[name], check_exact=True)


def test_missing_window_and_event_boundary_are_unknown():
    args = list(fixture())
    last = args[-1].index[-1]
    gap = args[1].index[-8]
    args[0]["open"].at[gap, "A"] = np.nan
    args[3].at[gap, "B"] = True
    result = monthly_alpha158_inputs(*args, Registry())
    assert pd.isna(result["MA20"].at[last, "A"]) and pd.isna(result["MA20"].at[last, "B"])
    assert pd.notna(result["MA20"].at[last, "C"])


def test_unknown_eligibility_and_incomplete_daily_grid_reject():
    args = list(fixture())
    args[-1] = args[-1].astype("boolean")
    args[-1].iloc[-1, 0] = pd.NA
    with pytest.raises(ValueError, match="eligibility"):
        monthly_alpha158_inputs(*args, Registry())
    args = list(fixture())
    args[1] = args[1].drop(args[1].index[3])
    with pytest.raises(ValueError, match="grid"):
        monthly_alpha158_inputs(*args, Registry())
