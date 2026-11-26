"""Native statistical callback for annual,validation-selected random forests.

This owns model fitting only;SignalEngine/native cash accounts own holdings,
execution,costs and returns. It never reads a future evaluation return.
"""

import hashlib

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor


def array_digest(values):
    values = np.ascontiguousarray(values, dtype="<f8")
    return hashlib.sha256(values.tobytes()).hexdigest()


class AnnualForest:
    """Refit first evaluation and each January;reuse that model within the year.

    Published empirical RF grid:300trees,depth1..6,and admissible split-feature
    counts from3,5,10,20,30,50. Choose validation pooled squared error,with
    deterministic ascending-grid tie breaking. No NAV/portfolio optimization.
    """

    def __init__(
        self,
        evaluation_dates,
        *,
        feature_names,
        seed,
        n_estimators=300,
        depths=(1, 2, 3, 4, 5, 6),
        feature_counts=(3, 5, 10, 20, 30, 50),
        n_jobs=2,
    ):
        self.dates = pd.DatetimeIndex(evaluation_dates)
        if (
            not len(self.dates)
            or not self.dates.is_unique
            or not self.dates.is_monotonic_increasing
            or self.dates.tz is not None
            or not self.dates.to_period("M").is_unique
        ):
            raise ValueError("Ordered unique monthly evaluation dates required")
        if (
            not feature_names
            or len(set(feature_names)) != len(feature_names)
            or not depths
            or not feature_counts
            or n_estimators < 1
        ):
            raise ValueError("Explicit forest fields and positive grid required")
        self.feature_names = list(feature_names)
        self.grid = [
            (int(d), int(f))
            for d in sorted(set(depths))
            for f in sorted(set(feature_counts))
            if 0 < f <= len(feature_names) and d > 0
        ]
        if not self.grid:
            raise ValueError("At least one admissible feature-count/depth pair required")
        self.seed, self.n_estimators, self.n_jobs = seed, n_estimators, n_jobs
        self.index = 0
        self.model = None
        self.fit_date = None
        self.fits, self.predictions = [], []

    def __call__(self, train_x, train_y, valid_x, valid_y, live_x):
        day = self.dates[self.index]
        self.index += 1
        if any(x.shape[1] != len(self.feature_names) for x in (train_x, valid_x, live_x)):
            raise ValueError("Exact forest input feature count required")
        if self.model is None or day.year != self.fit_date.year:
            trials = []
            best = float("inf")
            for depth, count in self.grid:
                model = RandomForestRegressor(
                    n_estimators=self.n_estimators,
                    max_depth=depth,
                    max_features=count,
                    criterion="squared_error",
                    min_samples_leaf=1,
                    min_samples_split=2,
                    bootstrap=True,
                    random_state=self.seed,
                    n_jobs=self.n_jobs,
                )
                model.fit(train_x, train_y)
                # Serial prediction makes sum order reproducible across runs.
                model.n_jobs = 1
                validation = model.predict(valid_x)
                loss = float(np.mean((validation - valid_y) ** 2))
                if not np.isfinite(loss):
                    raise ValueError("Finite validation loss required")
                trials.append(dict(depth=depth, max_features=count, validation_mse=loss))
                if loss < best:
                    best = loss
                    self.model = model
            self.fit_date = day
            self.fits.append(
                dict(
                    fit_decision=day.date().isoformat(),
                    training_rows=len(train_y),
                    validation_rows=len(valid_y),
                    train_x_sha256=array_digest(train_x),
                    train_y_sha256=array_digest(train_y),
                    valid_x_sha256=array_digest(valid_x),
                    valid_y_sha256=array_digest(valid_y),
                    selected_depth=self.model.max_depth,
                    selected_max_features=self.model.max_features,
                    validation_mse=best,
                    grid=trials,
                    importances=dict(zip(self.feature_names, self.model.feature_importances_.tolist())),
                )
            )
        prediction = self.model.predict(live_x)
        independent_mean = np.mean([tree.predict(live_x) for tree in self.model.estimators_], axis=0)
        if not np.allclose(prediction, independent_mean, rtol=1e-12, atol=1e-12):
            raise ValueError("Individual-tree average failed")
        self.predictions.append(
            dict(
                decision=day.date().isoformat(),
                actual_fit_decision=self.fit_date.date().isoformat(),
                prediction_range=float(np.ptp(prediction)),
                live_x_sha256=array_digest(live_x),
                prediction_sha256=array_digest(prediction),
                individual_tree_average_verified=True,
            )
        )
        return prediction
