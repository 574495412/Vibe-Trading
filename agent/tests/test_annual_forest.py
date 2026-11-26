import numpy as np
import pandas as pd

from src.quantlib.annual_forest import AnnualForest
from src.factors.registry import Registry


def test_annual_model_reuse_cannot_learn_from_new_within_year_datasets():
    rng = np.random.default_rng(42)
    x = rng.normal(size=(100, 3))
    y = x[:, 0] ** 2 - x[:, 1]
    x[:15, 2] = np.nan
    live = rng.normal(size=(20, 3))
    dates = pd.DatetimeIndex(["2023-03-31", "2023-04-28", "2024-01-31"])
    f = AnnualForest(
        dates, feature_names=["a", "b", "c"], seed=17, n_estimators=7, depths=(1, 2), feature_counts=(2, 3), n_jobs=1
    )
    first = f(x, y, x, y, live)
    within_year = f(x, -999 * y, x, -999 * y, live)
    assert np.array_equal(first, within_year) and len(f.fits) == 1
    changed = f(x, -y, x, -y, live)
    assert not np.array_equal(first, changed) and len(f.fits) == 2
    assert f.predictions[1]["actual_fit_decision"] == "2023-03-31"
    assert f.predictions[2]["actual_fit_decision"] == "2024-01-31"
    assert all(r["individual_tree_average_verified"] for r in f.predictions)


def test_unknown_interaction_and_common_macro_rank_invariance():
    stock = pd.DataFrame([[0.2, -0.3, 0.1], [0.2, -0.3, 0.1]], columns=list("abc"))
    macro = stock * 0 + 0.2
    macro.iloc[1] = np.nan
    registry = Registry()
    output = registry.compute(
        "core_macro_state_interaction",
        dict(close=stock + 100, ranked_stock_characteristic=stock, admitted_macro_state=macro),
    )
    assert output.iloc[1].isna().all()
    assert np.array_equal(output.iloc[0].rank().to_numpy(), stock.iloc[0].rank().to_numpy())
