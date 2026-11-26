"""Point-in-time macro release/consensus admission, without trading scores.

Caller-supplied provenance and publication clocks remain claims of the source;
this validator cannot certify that an archive was observable historically.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from backtest.loaders.historical_events import _utc


MEASUREMENT_FIELDS = (
    "series_id", "reference_period", "unit", "transformation", "seasonal_adjustment",
)
COMMON_FIELDS = (
    "release_id", *MEASUREMENT_FIELDS, "value", "version_id", "published_at",
    "available_at", "source_url", "content_sha256",
)
RELEASE_FIELDS = (*COMMON_FIELDS, "release_stage")
FORECAST_FIELDS = (*COMMON_FIELDS, "forecast_source_id", "forecast_statistic")
OUTPUT_FIELDS = (
    "release_id", *MEASUREMENT_FIELDS, "published_at", "available_at", "version_id",
    "actual_value", "actual_source_url", "actual_content_sha256", "forecast_source_id", "forecast_statistic",
    "forecast_version_id", "forecast_published_at", "forecast_available_at",
    "forecast_value", "forecast_source_url", "forecast_content_sha256",
    "surprise", "surprise_known", "status",
)


def _validate(frame, fields):
    if not isinstance(frame, pd.DataFrame) or not set(fields) <= set(frame):
        raise ValueError("Explicit macro release/forecast schema required")
    # Only exact duplicate source rows are harmless. No averaging across feeds.
    result = frame.loc[:, fields].drop_duplicates().copy()
    text_fields = set(fields) - {"value", "published_at", "available_at"}
    for field in text_fields:
        if not result[field].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
            raise ValueError("Nonempty macro measurement identities and provenance required")
    if not result.content_sha256.map(lambda v: bool(re.fullmatch(r"[0-9a-f]{64}", v))).all():
        raise ValueError("Macro source SHA256 required")
    for field in ("published_at", "available_at"):
        result[field] = _utc(result[field], field)
    if (result.available_at < result.published_at).any():
        raise ValueError("Availability cannot precede source publication")
    return result


def _number(value):
    # bool is not an economic observation; zero and negative numbers can be.
    if isinstance(value, (bool, np.bool_)):
        return np.nan
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return np.nan
    return number if np.isfinite(number) else np.nan


def admit_macro_surprises(releases, forecasts, *, as_of, forecast_source_id, forecast_statistic):
    """Pair initial releases with the last observable pre-publication forecast.

    Match the exact release, series, reference period, units, transformation
    (e.g. YoY versus MoM) and seasonal adjustment. Choose one explicitly named
    forecast provider and statistic (mean versus median). The latest available pre-release snapshot must itself
    match; an invalid newer snapshot cannot resurrect an older estimate.

    A forecast observable only during the actual-release processing delay is
    too late. Actual revisions never replace the initial-release surprise.
    Unavailable actuals produce no row; absent/incompatible/nonfinite forecasts
    produce explicit unknowns, never a zero or an imputed market expectation.
    Raw actual-minus-forecast is not standardized, clipped or interpreted as
    an equity trading direction. Source coverage is not inferred from rows.
    """
    cutoff = _utc([as_of], "as_of")[0]
    if not isinstance(forecast_source_id, str) or not forecast_source_id.strip():
        raise ValueError("One explicit forecast source required")
    if forecast_statistic not in {"mean", "median"}:
        raise ValueError("One explicit forecast mean/median statistic required")
    actual = _validate(releases, RELEASE_FIELDS)
    expected = _validate(forecasts, FORECAST_FIELDS)
    if not actual.release_stage.isin(["initial", "revision"]).all():
        raise ValueError("Explicit initial/revision release stage required")
    initial = actual[actual.release_stage.eq("initial")]
    if initial.duplicated("release_id").any():
        raise ValueError("One immutable initial observation per release identity required")
    if not expected.forecast_statistic.isin(["mean", "median"]).all():
        raise ValueError("Explicit forecast mean/median statistic required")
    if expected.duplicated(["forecast_source_id", "forecast_statistic", "release_id", "version_id"]).any():
        raise ValueError("Conflicting forecast versions")
    if expected.duplicated(["forecast_source_id", "forecast_statistic", "release_id", "available_at"]).any():
        raise ValueError("Conflicting forecast availability instants")
    initial = initial[(initial.published_at <= cutoff) & (initial.available_at <= cutoff)]
    expected = expected[expected.forecast_source_id.eq(forecast_source_id)
                        & expected.forecast_statistic.eq(forecast_statistic)]
    rows = []
    for release in initial.sort_values(["available_at", "release_id"]).itertuples(index=False):
        row = {field: getattr(release, field) for field in
               ("release_id", *MEASUREMENT_FIELDS, "published_at", "available_at", "version_id")}
        row.update(
            actual_value=_number(release.value), actual_source_url=release.source_url,
            actual_content_sha256=release.content_sha256, forecast_source_id=forecast_source_id,
            forecast_statistic=forecast_statistic,
            forecast_version_id=None, forecast_published_at=pd.NaT, forecast_available_at=pd.NaT,
            forecast_value=np.nan, forecast_source_url=None, forecast_content_sha256=None,
            surprise=np.nan, surprise_known=False, status="unknown_no_pre_release_forecast",
        )
        candidates = expected[
            expected.release_id.eq(release.release_id)
            & (expected.published_at < release.published_at)
            & (expected.available_at < release.published_at)
        ]
        if len(candidates):
            forecast = candidates.sort_values("available_at").iloc[-1]
            row.update(
                forecast_version_id=forecast.version_id, forecast_published_at=forecast.published_at,
                forecast_available_at=forecast.available_at, forecast_value=_number(forecast.value),
                forecast_source_url=forecast.source_url, forecast_content_sha256=forecast.content_sha256,
            )
            mismatch = [field for field in MEASUREMENT_FIELDS
                        if forecast[field] != getattr(release, field)]
            if mismatch:
                row["status"] = "unknown_measurement_mismatch:" + ",".join(mismatch)
            elif not np.isfinite(row["actual_value"]):
                row["status"] = "unknown_initial_actual_value"
            elif not np.isfinite(row["forecast_value"]):
                row["status"] = "unknown_forecast_value"
            else:
                surprise = row["actual_value"] - row["forecast_value"]
                if np.isfinite(surprise):
                    row.update(surprise=surprise, surprise_known=True, status="known")
                else:
                    row["status"] = "unknown_nonfinite_difference"
        rows.append(row)
    return pd.DataFrame(rows, columns=OUTPUT_FIELDS)
