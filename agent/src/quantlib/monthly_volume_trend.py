"""Causal monthly volume-trend characteristic; no portfolio or return math.

Independent mathematical adaptation of OpenSourceAP VolumeTrend. Reference
GPL code is neither imported nor executed. Calendar windows and per-date
eligible trimming differ explicitly from reference full-sample trimming.
"""

import numpy as np
import pandas as pd


def volume_trend_components(volume):
    if (not isinstance(volume, pd.DataFrame) or volume.empty
            or not isinstance(volume.index, pd.DatetimeIndex)
            or volume.index.tz is not None or not volume.index.is_unique
            or not volume.index.is_monotonic_increasing or not volume.columns.is_unique):
        raise ValueError("Unique ordered naive monthly panel required")
    months = volume.index.to_period("M")
    if not months.equals(pd.period_range(months[0], months[-1], freq="M")):
        raise ValueError("Complete monthly calendar grid required; do not compress gaps")
    values = np.asarray(volume, dtype=float)
    if np.isinf(values).any() or (np.isfinite(values) & (values < 0)).any():
        raise ValueError("Share volume must be nonnegative finite or explicit NaN")
    shape = values.shape
    slope = np.full(shape, np.nan)
    mean = np.full(shape, np.nan)
    count = np.zeros(shape, dtype=int)
    for end in range(len(volume)):
        start = max(0, end - 59)
        # Per-column contiguous reductions do not depend on DataFrame strides.
        for column in range(shape[1]):
            y = np.ascontiguousarray(values[start:end + 1, column])
            finite = np.isfinite(y)
            count[end, column] = int(finite.sum())
            if count[end, column] < 30:
                continue
            x = np.arange(start, end + 1, dtype=float)[finite]
            y = y[finite]
            avg = float(y.mean())
            if avg <= 0:
                continue
            x = x - x.mean()
            slope[end, column] = np.dot(x, y - avg) / np.dot(x, x)
            mean[end, column] = avg
    def frame(array):
        return pd.DataFrame(array, index=volume.index, columns=volume.columns)
    return dict(slope=frame(slope), mean=frame(mean), finite_months=frame(count))


def negative_monthly_volume_trend(panel):
    volume, eligible = panel["volume"], panel["selection_eligible"]
    if (not isinstance(eligible, pd.DataFrame) or not eligible.index.equals(volume.index)
            or not eligible.columns.equals(volume.columns) or eligible.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(dtype) for dtype in eligible.dtypes)):
        raise ValueError("Boolean as-of eligibility must be aligned and explicit")
    parts = volume_trend_components(volume)
    normalized = (parts["slope"] / parts["mean"]).where(eligible & volume.notna())
    result = normalized.copy()
    for date in normalized.index:
        available = normalized.loc[date].dropna()
        if available.empty:
            continue
        low, high = available.quantile([.01, .99], interpolation="linear")
        result.loc[date] = normalized.loc[date].where(normalized.loc[date].between(low, high))
    return -result
