"""Frozen, descriptive monthly rank-IC diagnostic; never an account return.

The caller must independently verify the complete session calendar, data
vintage, membership and identity. Missing future labels are reported and can
introduce selection bias; they never determine investable holdings here.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from research.high_quality_factors.price_types import reject_invalid_price_types


@dataclass(frozen=True)
class RankDiagnostic:
    per_date: pd.DataFrame
    by_period: pd.DataFrame
    by_year: pd.DataFrame
    unverified_tail: pd.Timestamp | None


def _summary(rows, key):
    output = []
    names = ("train", "validation", "oos") if key == "period" else range(2005, 2026)
    for name in names:
        group = rows.loc[rows[key] == name]
        valid = group["rank_ic"].dropna()
        output.append({key: name, "signal_dates": len(group), "valid_ic_dates": len(valid),
                       "coverage_status": "observed_dates_only" if len(group) else "no_signal_dates",
                       "mean_rank_ic": float(valid.mean()) if len(valid) else np.nan,
                       "median_rank_ic": float(valid.median()) if len(valid) else np.nan,
                       "positive_fraction": float((valid > 0).mean()) if len(valid) else np.nan,
                       "missing_label_pairs": int(group["missing_labels"].sum()),
                       "eligible_label_pairs": int(group.loc[group["missing_labels"].notna(), "valid_signals"].sum())})
    columns = [key, "signal_dates", "valid_ic_dates", "coverage_status", "mean_rank_ic", "median_rank_ic",
               "positive_fraction", "missing_label_pairs", "eligible_label_pairs"]
    return pd.DataFrame(output, columns=columns)


def monthly_rank_ic(adjusted_close, membership, scores):
    """Return frozen monthly 21-session diagnostic for 2005--2025.

    Inputs are exactly aligned date-by-security panels on a *complete verified*
    session-close calendar. This function checks structure, not the calendar's
    provenance or whether membership was actually available then. It excludes
    period-crossing labels before reading their outcomes and never uses future
    label availability to produce ``scores`` or ``membership``.
    """
    if any(not isinstance(x, pd.DataFrame) for x in (adjusted_close, membership, scores)):
        raise ValueError("inputs must be DataFrames")
    idx, ids = adjusted_close.index, adjusted_close.columns
    if (not isinstance(idx, pd.DatetimeIndex) or not len(idx) or idx.tz is None or idx.hasnans
            or not idx.is_unique or not idx.is_monotonic_increasing
            or len(set(idx.tz_convert("America/New_York").date)) != len(idx)):
        raise ValueError("calendar must be unique, increasing and timezone-aware")
    if not len(ids) or not ids.is_unique or ids.hasnans:
        raise ValueError("security IDs must be nonempty and unique")
    if any(not x.index.equals(idx) or not x.columns.equals(ids) for x in (membership, scores)):
        raise ValueError("all panels must share calendar and security IDs")
    if membership.isna().to_numpy().any() or not all(pd.api.types.is_bool_dtype(x) for x in membership.dtypes):
        raise ValueError("membership must be explicit boolean; unknowns need a separate receipt")
    reject_invalid_price_types(adjusted_close, "adjusted close")
    close = adjusted_close.astype(float)
    score = scores.astype(float)
    if np.isinf(close.to_numpy()).any() or np.isinf(score.to_numpy()).any():
        raise ValueError("prices and scores must be finite or missing")
    local = idx.tz_convert("America/New_York")
    rows = []
    for i in range(len(idx) - 1):
        date = local[i]
        if (date.year < 2005 or date.year > 2025
                or (date.year, date.month) == (local[i + 1].year, local[i + 1].month)):
            continue
        period = "train" if date.year <= 2017 else "validation" if date.year <= 2021 else "oos"
        end_year = {"train": 2017, "validation": 2021, "oos": 2025}[period]
        member = membership.iloc[i]
        signal = member & score.iloc[i].notna()
        record = {"date": idx[i], "year": date.year, "period": period,
                  "members": int(member.sum()), "valid_signals": int(signal.sum()),
                  "valid_pairs": None, "missing_labels": None, "rank_ic": np.nan,
                  "label_end": pd.NaT, "status": "missing_future_session"}
        if i + 21 < len(idx):
            end = local[i + 21]
            record["label_end"] = idx[i + 21]
            if end.year > end_year:
                record["status"] = "purged_period_boundary"
            else:
                current, future = close.iloc[i], close.iloc[i + 21]
                with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                    forward = future / current - 1.0
                pair = signal & current.notna() & future.notna() & (current > 0) & (future > 0) & np.isfinite(forward)
                count = int(pair.sum())
                record["valid_pairs"] = count
                record["missing_labels"] = int(signal.sum()) - count
                record["status"] = "insufficient_pairs"
                if count >= 30:
                    factor_rank = score.iloc[i][pair].rank(method="average")
                    forward_rank = forward[pair].rank(method="average")
                    if factor_rank.nunique() > 1 and forward_rank.nunique() > 1:
                        record["rank_ic"] = float(factor_rank.corr(forward_rank))
                        record["status"] = "ok"
                    else:
                        record["status"] = "undefined_rank_variance"
        rows.append(record)
    per_date = pd.DataFrame(rows, columns=["date", "year", "period", "members", "valid_signals",
                                           "valid_pairs", "missing_labels", "rank_ic", "label_end", "status"])
    # Without the next session, the last input row cannot be proven to be a
    # month end. Expose it as unresolved, never silently count or discard it.
    tail = idx[-1] if len(idx) and 2005 <= local[-1].year <= 2025 else None
    return RankDiagnostic(per_date, _summary(per_date, "period"), _summary(per_date, "year"), tail)
