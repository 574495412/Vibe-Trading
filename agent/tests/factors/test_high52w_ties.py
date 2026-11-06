import numpy as np
import pandas as pd
from src.factors.zoo.academic.high52w import compute


def test_equal_new_highs_stay_tied_under_independent_price_scaling():
    idx = pd.bdate_range("2020-01-01", periods=260)
    p = pd.DataFrame(
        {
            "low_price": np.linspace(1, 2, 260),
            "high_price": np.linspace(1000, 2000, 260),
            "off_high": np.linspace(3, 2, 260),
        },
        index=idx,
    )
    a = compute({"close": p})
    assert a.loc[idx[-1], "low_price"] == a.loc[idx[-1], "high_price"]
    b = compute({"close": p * pd.Series({"low_price": 10.0, "high_price": 0.01, "off_high": 1.0})})
    np.testing.assert_allclose(a.to_numpy(), b.to_numpy(), atol=1e-12, equal_nan=True)


def test_invalid_price_breaks_complete_window_without_creating_signal():
    p = pd.DataFrame({"a": np.linspace(1, 2, 260), "b": np.linspace(3, 1, 260)})
    for bad in [0.0, -1.0, np.inf, np.nan]:
        q = p.copy()
        q.loc[250, "a"] = bad
        assert compute({"close": q}).a.iloc[251:].isna().all()
    assert compute({"close": p}).iloc[:251].isna().all().all()
