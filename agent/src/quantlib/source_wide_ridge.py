"""Native statistical callback for the source wide Ridge preprocessing.

Training-month feature rows for normalization are supplied separately from
label-filtered regression rows. No validation/live data fits preprocessing;
raw UNKNOWN values remain in input artifacts. Zero imputation is solely the
source Fillna operation after transformation,not an observed financial fact.
"""
import numpy as np
import sklearn
from sklearn.linear_model import Ridge

from src.quantlib.annual_forest import array_digest


class SourceWideRidge:
    def __init__(self, normalization_x, feature_names):
        if sklearn.__version__ != "1.9.1":
            raise ValueError("Pinned native sklearn1.9.1 required")
        self.names = list(feature_names)
        if not self.names or len(set(self.names)) != len(self.names):
            raise ValueError("Unique ordered feature names required")
        raw = self._matrix(normalization_x)
        self.median, self.scale = np.full(len(self.names), np.nan), np.full(len(self.names), np.nan)
        for i in range(len(self.names)):
            column = raw[:, i]
            known = column[np.isfinite(column)]
            if len(known):
                mid = float(np.median(known))
                mad = float(np.median(np.abs(known - mid)))
                self.median[i], self.scale[i] = mid, (mad + 1e-12) * 1.4826
        self.normalization_rows = len(raw)
        self.normalization_hash = array_digest(raw)
        self.model, self.last_record = None, None

    def _matrix(self, values):
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or not len(array) or array.shape[1] != len(self.names) or np.isinf(array).any():
            raise ValueError("Aligned nonempty finite-or-NaN feature matrix required")
        return array

    def transform(self, values):
        raw = self._matrix(values)
        transformed = np.clip((raw - self.median) / self.scale, -3, 3)
        # Source Fillna after fitted RobustZScoreNorm. This never overwrites raw.
        return np.where(np.isnan(transformed), 0., transformed)

    def __call__(self, train_x, train_y, valid_x, valid_y, live_x):
        raw_train, raw_valid, raw_live = [self._matrix(v) for v in [train_x, valid_x, live_x]]
        y, z = np.asarray(train_y,dtype=float), np.asarray(valid_y,dtype=float)
        if y.shape != (len(raw_train),) or z.shape != (len(raw_valid),) or not np.isfinite(y).all() or not np.isfinite(z).all():
            raise ValueError("One finite matured label per admitted train/valid row required")
        x, v, live = [self.transform(value) for value in [raw_train, raw_valid, raw_live]]
        self.model = Ridge(alpha=.05, fit_intercept=False, copy_X=False, solver="auto")
        self.model.fit(x,y)
        prediction = self.model.predict(live)
        if prediction.shape != (len(raw_live),) or not np.isfinite(prediction).all():
            raise ValueError("One finite model prediction per live asset required")
        self.last_record = dict(
            estimator="ridge", alpha=.05, fit_intercept=False, include_valid=False, solver="auto",
            sklearn_version=sklearn.__version__, training_rows=len(y), validation_rows=len(z), live_rows=len(raw_live),
            normalization_rows=self.normalization_rows, normalization_x_sha256=self.normalization_hash,
            allmissing_normalization_fields=[name for name,mid in zip(self.names,self.median,strict=True) if np.isnan(mid)],
            normalization_median_sha256=array_digest(self.median), normalization_scale_sha256=array_digest(self.scale),
            coefficients_sha256=array_digest(self.model.coef_), prediction_sha256=array_digest(prediction),
            training_RMSE=float(np.sqrt(np.mean((self.model.predict(x)-y)**2))),
            validation_RMSE=float(np.sqrt(np.mean((self.model.predict(v)-z)**2))),
            raw_inputs_not_imputed=True, imputation_only_transformed_model_matrix=True,
            train_x_sha256=array_digest(raw_train), train_y_sha256=array_digest(y),
            valid_x_sha256=array_digest(raw_valid), valid_y_sha256=array_digest(z), live_x_sha256=array_digest(raw_live),
        )
        return prediction
