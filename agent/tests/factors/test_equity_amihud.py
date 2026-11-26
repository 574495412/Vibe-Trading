import numpy as np
import pandas as pd
import pytest

from src.factors.zoo.core.equity_amihud_22 import compute


def inputs():
    dates = pd.bdate_range("2020-01-01", periods=90)
    close = pd.DataFrame({"A": 100 * 1.01 ** np.arange(90), "B": 50 * 1.005 ** np.arange(90)}, index=dates)
    return {"close": close, "nominal_close": close.copy(), "volume": close * 0 + 1000}


def test_formula_and_split_unit_invariance():
    panel = inputs()
    result = compute(panel)
    assert result.iloc[:22].isna().all().all()
    assert result.iloc[22, 0] == pytest.approx(np.mean(.01 / (panel["nominal_close"].A.iloc[1:23] * 1000)) * 1e6)
    # Nominal share units change on a split while the return feature is continuous.
    split = {k: f.copy() for k, f in panel.items()}
    split["nominal_close"].iloc[30:] /= 2
    split["volume"].iloc[30:] *= 2
    pd.testing.assert_frame_equal(result, compute(split))


@pytest.mark.parametrize("key", ["close", "nominal_close", "volume"])
@pytest.mark.parametrize("value", [np.nan, 0, -1, np.inf])
def test_invalid_observation_cannot_be_filled(key, value):
    panel = inputs()
    panel[key].iloc[40, 0] = value
    result = compute(panel)
    end = 63 if key == "close" else 62
    assert result.A.iloc[40:end].isna().all()
    assert pd.notna(result.A.iloc[end])
    assert result.B.iloc[40:].notna().all()


def test_prefix_and_axes():
    panel = inputs()
    expected = compute(panel)
    changed = {k: f.copy() for k, f in panel.items()}
    for f in changed.values():
        f.iloc[50:] *= 20
    pd.testing.assert_frame_equal(expected.iloc[:50], compute(changed).iloc[:50])
    pd.testing.assert_frame_equal(expected.iloc[:50], compute({k: f.iloc[:50] for k, f in panel.items()}))
    panel["nominal_close"] = panel["nominal_close"].iloc[:, ::-1]
    with pytest.raises(ValueError, match="identical"):
        compute(panel)
