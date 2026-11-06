import numpy as np
import pandas as pd
import pytest

from src.factors.zoo.core.sue_monthly import compute


def test_formula_causality_and_scale():
    index = pd.date_range("2020-01-31", periods=48, freq="ME")
    values = np.arange(48, dtype=float) ** 2 + np.sin(np.arange(48))
    eps = pd.DataFrame({"a": values, "b": values / 10}, index=index)
    result = compute({"fund:basic_eps_snapshot": eps})
    delta = np.array([values[35 - 3 * j] - values[23 - 3 * j] for j in range(8)])
    assert result.iloc[:35].isna().all().all()
    assert result.iloc[35, 0] == pytest.approx(delta[0] / np.std(delta, ddof=0))
    np.testing.assert_allclose(result.a, result.b, equal_nan=True)
    changed = eps.copy()
    changed.iloc[40:] = -999
    pd.testing.assert_frame_equal(result.iloc[:40], compute({"fund:basic_eps_snapshot": changed}).iloc[:40])


def test_constant_history_missing_and_calendar_gaps():
    index = pd.date_range("2020-01-31", periods=40, freq="ME")
    constant = pd.DataFrame({"a": np.ones(40)}, index=index)
    assert compute({"fund:basic_eps_snapshot": constant}).isna().all().all()
    constant.a = np.arange(40, dtype=float) ** 2
    constant.iloc[20, 0] = np.nan
    assert compute({"fund:basic_eps_snapshot": constant}).isna().all().all()
    with pytest.raises(ValueError, match="consecutive"):
        compute({"fund:basic_eps_snapshot": constant.drop(index[10])})
