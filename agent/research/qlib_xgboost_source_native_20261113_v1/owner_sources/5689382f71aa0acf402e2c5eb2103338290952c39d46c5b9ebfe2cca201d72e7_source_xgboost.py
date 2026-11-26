"""Statistical callback for native learning clocks;no execution/NAV engine.

Explicit ARM compatibility adaptation of pinned Qlib XGBModel,not its old
Python/NumPy/XGBoost environment. Source default fit rounds and all-tree
prediction are retained;unused YAML n_estimators is not a round control.
"""
from importlib import import_module

import numpy as np

from src.quantlib.annual_forest import array_digest


def source_zscore_labels(labels, eligible):
    if not labels.index.equals(eligible.index) or not labels.columns.equals(eligible.columns):
        raise ValueError("Aligned label/eligibility axes required")
    data = labels.where(eligible & np.isfinite(labels))
    std = data.std(axis=1, ddof=1).where(lambda x: x > 0)
    return data.sub(data.mean(axis=1), axis=0).div(std, axis=0)


class SourceXGBoost:
    def __init__(self, feature_names, *, backend=None, num_boost_round=1000, early_stopping_rounds=50):
        self.backend = backend if backend is not None else import_module("xgboost")
        if self.backend.__version__ != "2.1.4":
            raise ValueError("Pinned isolated XGBoost2.1.4 required")
        if not feature_names or len(set(feature_names)) != len(feature_names):
            raise ValueError("Ordered unique model field names required")
        if any(type(v) is not int or v < 1 for v in [num_boost_round, early_stopping_rounds]):
            raise ValueError("Positive fit rounds/patience required")
        self.names = list(feature_names)
        self.rounds, self.patience = num_boost_round, early_stopping_rounds
        self.params = dict(eval_metric="rmse", colsample_bytree=.8879, eta=.0421, max_depth=8,
                           n_estimators=647, subsample=.8789, nthread=2, seed=0,
                           objective="reg:squarederror", booster="gbtree", tree_method="exact", base_score=.5,
                           gamma=0, min_child_weight=1, max_delta_step=0, reg_alpha=0, reg_lambda=1,
                           colsample_bylevel=1, colsample_bynode=1, verbosity=1)
        self.model, self.last_record = None, None

    def __call__(self, train_x, train_y, valid_x, valid_y, live_x):
        arrays = [np.asarray(v, dtype=float) for v in [train_x, train_y, valid_x, valid_y, live_x]]
        train_x, train_y, valid_x, valid_y, live_x = arrays
        for matrix in [train_x, valid_x, live_x]:
            if (matrix.ndim != 2 or matrix.shape[1] != len(self.names) or not len(matrix)
                    or np.isinf(matrix).any() or not np.isfinite(matrix).any(axis=1).all()):
                raise ValueError("Finite-or-NaN model fields and observed live rows required")
        if (train_y.shape != (len(train_x),) or valid_y.shape != (len(valid_x),)
                or not np.isfinite(train_y).all() or not np.isfinite(valid_y).all()):
            raise ValueError("One finite already-matured target per training/validation row required")
        train = self.backend.DMatrix(train_x, label=train_y, feature_names=self.names)
        valid = self.backend.DMatrix(valid_x, label=valid_y, feature_names=self.names)
        history = {}
        self.model = self.backend.train(self.params, train, num_boost_round=self.rounds,
                evals=[(train, "train"), (valid, "valid")], early_stopping_rounds=self.patience,
                evals_result=history, verbose_eval=False)
        prediction = self.model.predict(self.backend.DMatrix(live_x, feature_names=self.names), iteration_range=(0, 0))
        if prediction.shape != (len(live_x),) or not np.isfinite(prediction).all():
            raise ValueError("One finite model prediction per live asset required")
        self.last_record = dict(
            backend_version=self.backend.__version__, training_rows=len(train_y), validation_rows=len(valid_y),
            live_rows=len(live_x), parameters=self.params, maximum_fit_rounds=self.rounds,
            early_stopping_rounds=self.patience, best_iteration=int(self.model.best_iteration),
            actual_boosted_rounds=int(self.model.num_boosted_rounds()), best_validation_RMSE=float(self.model.best_score),
            prediction_uses_all_saved_trees=True, unused_source_yaml_n_estimators=647,
            train_x_sha256=array_digest(train_x), train_y_sha256=array_digest(train_y),
            valid_x_sha256=array_digest(valid_x), valid_y_sha256=array_digest(valid_y),
            live_x_sha256=array_digest(live_x), prediction_sha256=array_digest(prediction),
            prediction_dtype=str(prediction.dtype),
        )
        return prediction
