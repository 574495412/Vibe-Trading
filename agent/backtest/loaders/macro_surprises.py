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


def admit_macro_surprises(releases, forecasts, *, as_of, forecast_source_id, forecast_statistic,
                          allow_unspecified_consensus=False):
    """Pair initial releases with the last observable pre-publication forecast.

    Match the exact release, series, reference period, units, transformation
    (e.g. YoY versus MoM) and seasonal adjustment. Choose one explicitly named
    forecast provider and statistic (mean versus median). A caller may explicitly
    opt into a publisher's ``consensus_unspecified`` label; this does not infer
    its statistical definition or certify a provider-specific survey. The latest available pre-release snapshot must itself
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
    if not isinstance(allow_unspecified_consensus, bool):
        raise ValueError("Explicit boolean unspecified-consensus opt-in required")
    statistics = {"mean", "median"}
    if allow_unspecified_consensus:
        statistics.add("consensus_unspecified")
    if forecast_statistic not in statistics:
        raise ValueError("One explicit forecast mean/median statistic required")
    actual = _validate(releases, RELEASE_FIELDS)
    expected = _validate(forecasts, FORECAST_FIELDS)
    if not actual.release_stage.isin(["initial", "revision"]).all():
        raise ValueError("Explicit initial/revision release stage required")
    initial = actual[actual.release_stage.eq("initial")]
    if initial.duplicated("release_id").any():
        raise ValueError("One immutable initial observation per release identity required")
    if not expected.forecast_statistic.isin(statistics).all():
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


def monthly_macro_surprise_states(releases, forecasts, decisions, *, series_id,
                                  forecast_source_id, forecast_statistic,
                                  calendar_name='XNYS', allow_unspecified_consensus=False):
    """Latest original-release surprise at actual completed month-end closes.

    Local common-state input extension, without stock scores or allocation.
    Select the latest known original measurement BEFORE checking its forecast.
    A missing/invalid latest forecast cannot resurrect an older known surprise.
    The monthly reference must equal decision month minus one; sparse or stale
    actuals remain unknown. Raw differences retain percentage-point units.
    """
    from decimal import Decimal
    import exchange_calendars as xcals

    if (not isinstance(decisions, pd.DatetimeIndex) or decisions.empty
            or decisions.tz is not None or not decisions.is_unique
            or not decisions.is_monotonic_increasing
            or not decisions.equals(decisions.normalize())
            or not isinstance(series_id, str) or not series_id.strip()):
        raise ValueError('Ordered unique naive month-end decisions and series required')
    # Reuse the owning release/forecast validation even if nothing is visible yet.
    _validate(releases, RELEASE_FIELDS)
    _validate(forecasts, FORECAST_FIELDS)
    target = releases[(releases.series_id == series_id) & (releases.release_stage == 'initial')]
    if (not target.reference_period.map(lambda x: isinstance(x, str)
            and bool(re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', x))).all()
            or target.duplicated(['series_id', 'reference_period']).any()):
        raise ValueError('One monthly initial release per series/reference required')
    first = decisions[0].to_period('M').start_time
    last = decisions[-1].to_period('M').end_time.normalize()
    calendar = xcals.get_calendar(calendar_name, start=first - pd.Timedelta(days=7),
                                  end=last + pd.Timedelta(days=7))
    sessions = calendar.sessions_in_range(first, last)
    ends = pd.Series(sessions, index=sessions).groupby(sessions.to_period('M')).max()
    if not decisions.isin(pd.DatetimeIndex(ends)).all():
        raise ValueError('Actual exchange month-end sessions required')
    rows = []
    for decision in decisions:
        clock = calendar.session_close(decision)
        admitted = admit_macro_surprises(releases, forecasts, as_of=clock,
            forecast_source_id=forecast_source_id, forecast_statistic=forecast_statistic,
            allow_unspecified_consensus=allow_unspecified_consensus)
        visible = admitted[admitted.series_id == series_id].sort_values(
            ['reference_period', 'published_at'])
        expected_period = str(decision.to_period('M') - 1)
        row = dict(decision=decision, decision_at=clock, series_id=series_id,
            expected_reference_period=expected_period, reference_period=None,
            release_id=None, state_known=False, risk_high=None,
            surprise=np.nan, actual_value=np.nan, forecast_value=np.nan,
            published_at=pd.NaT, available_at=pd.NaT,
            forecast_published_at=pd.NaT, forecast_available_at=pd.NaT,
            actual_content_sha256=None, forecast_content_sha256=None,
            status='unknown_no_initial_release')
        if len(visible):
            selected = visible.iloc[-1]
            for field in ('reference_period', 'release_id', 'actual_value',
                          'forecast_value', 'surprise', 'published_at', 'available_at',
                          'forecast_published_at', 'forecast_available_at',
                          'actual_content_sha256', 'forecast_content_sha256'):
                row[field] = selected[field]
            if selected.reference_period != expected_period:
                row['status'] = 'unknown_expected_monthly_reference'
            elif not selected.surprise_known:
                row['status'] = selected.status
            else:
                # Preserve exact sign of source decimal observations, including0.
                difference = Decimal(str(selected.actual_value)) - Decimal(str(selected.forecast_value))
                row.update(state_known=True, risk_high=bool(difference > 0), status='known')
        rows.append(row)
    return pd.DataFrame(rows)
