"""Published-fraction algebra, full support and no future/source substitution."""

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry

FACTOR = "core_neg_finra_short_ratio_21"


def inputs():
    index = pd.bdate_range("2023-01-02",periods=100)
    total = pd.DataFrame({"A":100.,"B":200.},index=index)
    short = total * pd.DataFrame({"A":.5,"B":.2},index=index)
    return dict(close=total*0+50,finra_short_volume=short,finra_total_volume=total)


def test_real_zero_and_published_short_already_include_exempt():
    panel = inputs()
    # Exempt is deliberately not a dependency; a caller cannot add it twice.
    panel["short_exempt_volume"] = panel["finra_short_volume"] * .8
    result = Registry().compute(FACTOR,panel)
    assert result.iloc[:20].isna().all().all()
    assert result.iloc[-1].to_dict() == pytest.approx({"A":-.5,"B":-.2})
    panel["finra_short_volume"].loc[:,"A"] = 0
    assert Registry().compute(FACTOR,panel).iloc[-1].A == 0


@pytest.mark.parametrize("invalid", [np.nan,-1,101])
def test_one_bad_source_day_keeps_whole21session_window_unknown(invalid):
    panel = inputs()
    panel["finra_short_volume"].iloc[40,0] = invalid
    result = Registry().compute(FACTOR,panel)
    assert result.iloc[40:61,0].isna().all()
    assert result.iloc[61,0] == -.5
    assert result.iloc[50,1] == pytest.approx(-.2)


def test_zero_denominator_is_not_zero_short_fraction():
    panel = inputs();panel["finra_total_volume"].iloc[40,0] = 0
    result = Registry().compute(FACTOR,panel)
    assert result.iloc[40:61,0].isna().all()


def test_equal_day_average_and_same_day_share_scale_invariance():
    panel = inputs()
    panel["finra_short_volume"].iloc[-1,0] = 80
    expected = -(20*.5+.8)/21
    original = Registry().compute(FACTOR,panel)
    assert original.iloc[-1,0] == pytest.approx(expected)
    panel["finra_short_volume"].iloc[-1] *= 10
    panel["finra_total_volume"].iloc[-1] *= 10
    pd.testing.assert_frame_equal(original,Registry().compute(FACTOR,panel),check_exact=True)


def test_future_volume_changes_cannot_rewrite_earlier_values():
    panel = inputs();original=Registry().compute(FACTOR,panel)
    changed=deepcopy(panel);changed["finra_short_volume"].iloc[61:] = 0
    pd.testing.assert_frame_equal(original.iloc[:61],Registry().compute(FACTOR,changed).iloc[:61],check_exact=True)
