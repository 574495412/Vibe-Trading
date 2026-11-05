import numpy as np
import pandas as pd
import pytest

from research.factor_quality_upgrade_20261105_v1.conservative_profitability import compute


def panel(cfo=(20, 20, 20), income=(10, -100, 30)):
    idx = pd.date_range("2025-01-01", periods=3, tz="UTC")
    return {
        "fund:cfo": pd.DataFrame({"A": cfo}, index=idx, dtype=float),
        "fund:net_income": pd.DataFrame({"A": income}, index=idx, dtype=float),
        "fund:total_assets": pd.DataFrame({"A": [100]*3}, index=idx, dtype=float),
        "available_at": pd.DataFrame({"A": idx - pd.Timedelta(hours=1)}, index=idx),
    }


def test_loss_does_not_improve_quality_and_cash_caps_earnings():
    assert compute(panel())["A"].tolist() == [0.1, -1.0, 0.2]


@pytest.mark.parametrize("key", ["fund:cfo", "fund:net_income", "fund:total_assets"])
@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_missing_or_nonfinite_leg_is_never_replaced(key, bad):
    p = panel(); p[key].iloc[1, 0] = bad
    assert pd.isna(compute(p).iloc[1, 0])


@pytest.mark.parametrize("assets", [0, -100])
def test_assets_must_be_positive(assets):
    p = panel(); p["fund:total_assets"].iloc[1, 0] = assets
    assert pd.isna(compute(p).iloc[1, 0])


def test_late_and_missing_availability_stay_unknown():
    p = panel()
    p["available_at"].iloc[0, 0] = p["available_at"].index[0] + pd.Timedelta(seconds=1)
    p["available_at"].iloc[1, 0] = pd.NaT
    assert compute(p).iloc[:2, 0].isna().all()


def test_future_rows_cannot_change_past_scores():
    p = panel(); before = compute(p).iloc[:2].copy()
    for k in ("fund:cfo", "fund:net_income", "fund:total_assets"):
        p[k].iloc[2, 0] *= 10000
    pd.testing.assert_frame_equal(before, compute(p).iloc[:2])


def test_misaligned_or_naive_data_is_rejected():
    p = panel(); p["fund:cfo"] = p["fund:cfo"].rename(columns={"A": "B"})
    with pytest.raises(ValueError, match="aligned"):
        compute(p)
    p = panel(); p["available_at"]["A"] = p["available_at"]["A"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone"):
        compute(p)
