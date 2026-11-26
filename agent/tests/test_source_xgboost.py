import numpy as np
import pandas as pd
import pytest

from src.quantlib.source_xgboost import SourceXGBoost, source_zscore_labels


def test_source_label_zscore_is_sample_std_not_rank():
    labels = pd.DataFrame([[1., 2., 8., 100.], [2., 2., 2., 2.]], columns=list("ABCD"))
    eligible = labels.notna()
    eligible.iloc[0, -1] = False
    actual = source_zscore_labels(labels, eligible)
    expected = (np.array([1., 2., 8.]) - 11/3) / np.std([1., 2., 8.], ddof=1)
    np.testing.assert_allclose(actual.iloc[0, :3], expected)
    assert pd.isna(actual.iloc[0, -1]) and actual.iloc[1].isna().all()


def data():
    rng = np.random.default_rng(392)
    x = rng.normal(size=(200, 4))
    x[:, -1] = np.nan
    y = x[:, 0] ** 2 + np.sin(x[:, 1])
    return x[:140], y[:140], x[140:180], -y[140:180], x[180:]


def test_synthetic_fit_saved_model_and_all_tree_prediction():
    backend = pytest.importorskip("xgboost")
    model = SourceXGBoost(list("ABCD"), backend=backend, num_boost_round=8, early_stopping_rounds=2)
    args = data()
    predicted = model(*args)
    assert np.isfinite(predicted).all() and np.ptp(predicted) > 0
    assert model.last_record["prediction_uses_all_saved_trees"]
    assert model.last_record["actual_boosted_rounds"] > model.last_record["best_iteration"] + 1
    raw = model.model.save_raw(raw_format="ubj")
    loaded = backend.Booster()
    loaded.load_model(raw)
    np.testing.assert_array_equal(predicted, loaded.predict(backend.DMatrix(args[-1], feature_names=list("ABCD")), iteration_range=(0, 0)))
    one = loaded.predict(backend.DMatrix(args[-1][:1], feature_names=list("ABCD")), iteration_range=(0, 0))
    assert one[0] == predicted[0]


def test_synthetic_repeat_deterministic_and_unused_yaml_not_round_count():
    backend = pytest.importorskip("xgboost")
    args = data()
    first = SourceXGBoost(list("ABCD"), backend=backend, num_boost_round=5, early_stopping_rounds=2)
    second = SourceXGBoost(list("ABCD"), backend=backend, num_boost_round=5, early_stopping_rounds=2)
    np.testing.assert_array_equal(first(*args), second(*args))
    assert first.last_record["unused_source_yaml_n_estimators"] == 647
    assert first.last_record["actual_boosted_rounds"] <= 5
    bad = list(args)
    bad[0] = bad[0].copy()
    bad[0][0, 0] = np.inf
    with pytest.raises(ValueError, match="model fields"):
        first(*bad)
