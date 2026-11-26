"""Independent cross-sectional trend slopes and causal calendar smoothing.

Mathematical adaptation of pinned OpenSourceAP TrendFactor; no GPL code is
imported/copied, no portfolio state or funded account returns are computed.
"""
import numpy as np
import pandas as pd
from scipy.linalg import qr


def trend_cross_section(x, y):
    """OLS with intercept, source-style feature QR omission and zero coefficients.

    Unknown regressions remain unknown; an all-constant design is rejected
    rather than creating a fitted alphabetical stock-selection signal.
    """
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.ndim != 2 or y.shape != (len(x),):
        raise ValueError('Aligned cross-sectional design and target required')
    valid = np.isfinite(x).all(axis=1) & np.isfinite(y)
    x, y = x[valid], y[valid]
    record = dict(rows=len(x), kept_columns=[], omitted_columns=[], status='unknown')
    if len(x) < 2:
        return None, record
    varying = np.flatnonzero(np.ptp(x, axis=0) != 0)
    if not len(varying):
        return None, record
    normalized = x[:, varying]/np.linalg.norm(x[:, varying], axis=0)
    _, r, pivot = qr(normalized, mode='economic', pivoting=True)
    diagonal = np.abs(np.diag(r))
    tolerance = np.finfo(float).eps * max(normalized.shape) * diagonal.max()
    rank = int((diagonal > tolerance).sum())
    retained = sorted(varying[pivot[:rank]].tolist())
    if not retained:
        return None, record
    design = np.column_stack([np.ones(len(x)), x[:, retained]])
    fitted = np.linalg.pinv(design, rcond=1e-15) @ y
    if not np.isfinite(fitted).all():
        return None, record
    slopes = np.zeros(x.shape[1])
    slopes[retained] = fitted[1:]
    record.update(status='fitted', kept_columns=retained,
                  omitted_columns=[i for i in range(x.shape[1]) if i not in retained],
                  intercept=float(fitted[0]), design_rank=int(np.linalg.matrix_rank(design)))
    return slopes, record


def lagged_trend_coefficients(features, labels, label_ends, eligible):
    """Average the preceding twelve calendar rows whose next-month labels mature.

    Current prediction eligibility is independent of its future label. The
    coefficient table can be prepared in a batch; only admitted historical
    rows can influence an earlier decision, including under future mutations.
    """
    if not features:
        raise ValueError('Nonempty ordered feature dictionary required')
    dates, columns = labels.index, labels.columns
    if (not isinstance(dates, pd.DatetimeIndex) or dates.empty or dates.tz is not None
            or not dates.is_unique or not dates.is_monotonic_increasing or not columns.is_unique
            or not np.all(np.diff(dates.to_period('M').asi8) == 1)):
        raise ValueError('Consecutive unique local monthly feature grid required')
    if (not eligible.index.equals(dates) or not eligible.columns.equals(columns)
            or not label_ends.index.equals(dates)
            or not pd.api.types.is_datetime64_any_dtype(label_ends.dtype) or label_ends.dt.tz is not None):
        raise ValueError('Exactly aligned eligibility and local label endpoints required')
    for name, frame in features.items():
        if not frame.index.equals(dates) or not frame.columns.equals(columns):
            raise ValueError('Exactly aligned moving-average features required')
    for day, end in label_ends.items():
        if pd.notna(end) and (end <= day or end.to_period('M') != day.to_period('M')+1):
            raise ValueError('Next-calendar-month label endpoint required')
    names = list(features)
    coefficients = pd.DataFrame(np.nan, index=dates, columns=names)
    regressions = []
    for day in dates:
        if pd.isna(label_ends.at[day]):
            regressions.append(dict(month=str(day.date()), label_end=None, status='unknown', rows=0))
            continue
        x = np.column_stack([features[name].loc[day].to_numpy(dtype=float) for name in names])
        y = labels.loc[day].where(eligible.loc[day].eq(True)).to_numpy(dtype=float)
        slopes, record = trend_cross_section(x, y)
        if slopes is not None:
            coefficients.loc[day] = slopes
        regressions.append(dict(month=str(day.date()), label_end=str(label_ends.at[day].date()), **record))
    average = pd.DataFrame(np.nan, index=dates, columns=names)
    clocks = []
    for day in dates:
        lower = (day.to_period('M')-12).start_time
        history = dates[(dates >= lower) & (dates < day) & label_ends.le(day).to_numpy()]
        selected = coefficients.reindex(history)
        average.loc[day] = selected.mean(axis=0, skipna=True)
        clocks.append(dict(decision=str(day.date()), coefficient_months=[str(t.date()) for t in history],
                           fitted_months=int(selected.notna().all(axis=1).sum()),
                           latest_mature_label_end=str(label_ends.reindex(history).max().date()) if len(history) else None))
    return dict(averaged_coefficients=average, fitted_coefficients=coefficients,
                regressions=regressions, clocks=clocks)
