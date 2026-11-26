import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry
from src.quantlib.monthly_volume_trend import volume_trend_components, negative_monthly_volume_trend


def panel(n=72):
    index = pd.date_range("2018-01-31", periods=n, freq="ME")
    time = np.arange(n, dtype=float)
    volume = pd.DataFrame({f"S{i}": 1000 + (i - 3) * time for i in range(7)}, index=index)
    return dict(volume=volume, selection_eligible=pd.DataFrame(True, index=index, columns=volume.columns))


def test_ols_intercept_direction_and_minimum_observations():
    p = panel()
    parts = volume_trend_components(p["volume"])
    assert parts["slope"].iloc[:29].isna().all().all()
    assert parts["slope"].iloc[-1, 0] == pytest.approx(-3)
    assert parts["mean"].iloc[-1, 0] == pytest.approx(np.mean(1000 - 3 * np.arange(12, 72)))
    assert parts["finite_months"].iloc[-1, 0] == 60
    actual = Registry().compute("core_neg_monthly_volume_trend", p)
    assert actual.iloc[-1, 1] > 0 and actual.iloc[-1, 5] < 0
    assert actual.iloc[-1, 3] == pytest.approx(0)
    assert actual.iloc[-1, [0, 6]].isna().all()


def test_missing_months_count_but_never_compress_time():
    p = panel()
    p["volume"].iloc[12:42, 2] = np.nan
    parts = volume_trend_components(p["volume"])
    assert parts["finite_months"].iloc[-1, 2] == 30
    assert parts["slope"].iloc[-1, 2] == pytest.approx(-1)
    p["volume"].iloc[-1, 2] = np.nan
    assert np.isnan(volume_trend_components(p["volume"])["slope"].iloc[-1, 2])


def test_true_future_perturbation_and_truncation_preserve_past():
    p = panel()
    original = negative_monthly_volume_trend(p)
    changed = {k: v.copy() for k, v in p.items()}
    changed["volume"].iloc[55:] *= 71
    changed["selection_eligible"].iloc[55:, :3] = False
    pd.testing.assert_frame_equal(original.iloc[:55], negative_monthly_volume_trend(changed).iloc[:55], check_exact=True)
    pd.testing.assert_frame_equal(original.iloc[:55], negative_monthly_volume_trend({k: v.iloc[:55] for k, v in p.items()}), check_exact=True)


def test_share_unit_scaling_and_current_eligibility():
    p = panel()
    actual = negative_monthly_volume_trend(p)
    p["volume"] *= 100
    pd.testing.assert_frame_equal(actual, negative_monthly_volume_trend(p), check_exact=False, atol=1e-16, rtol=1e-14)
    p["selection_eligible"].iloc[-1, 2] = False
    assert pd.isna(negative_monthly_volume_trend(p).iloc[-1, 2])


def test_zero_volume_and_ties_are_known_without_fake_growth():
    p = panel()
    p["volume"].loc[:, :] = 1000
    assert negative_monthly_volume_trend(p).iloc[-1].eq(0).all()
    p["volume"].loc[:, :] = 0
    assert negative_monthly_volume_trend(p).isna().all().all()


@pytest.mark.parametrize("mutation", ["gap", "duplicate", "negative", "infinite", "numeric_eligibility"])
def test_rejects_invalid_contract(mutation):
    p = panel()
    if mutation == "gap":
        p = {k: v.drop(v.index[5]) for k, v in p.items()}
    elif mutation == "duplicate":
        for v in p.values():
            v.index = pd.DatetimeIndex([v.index[0], *v.index[:-1]])
    elif mutation == "negative":
        p["volume"].iloc[-1, 0] = -1
    elif mutation == "infinite":
        p["volume"].iloc[-1, 0] = np.inf
    else:
        p["selection_eligible"] = p["selection_eligible"].astype(int)
    with pytest.raises(ValueError):
        negative_monthly_volume_trend(p)
