"""Cleveland Fed chart-vintage model points; not market survey consensus.

The source retains daily historical points. Their clocks are reconstructed
from date labels, not certified historical first-seen/feed timestamps.
"""

from __future__ import annotations

import hashlib
import json
import re

import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.macro_surprises import (
    FORECAST_FIELDS,
    MEASUREMENT_FIELDS,
    RELEASE_FIELDS,
    _number,
    _validate,
)

SOURCE_ID = "CLEVELAND_FED_INFLATION_NOWCAST"
SERIES = {
    "CPI Inflation": "CPI",
    "Core CPI Inflation": "CORE_CPI",
    "PCE Inflation": "PCE",
    "Core PCE Inflation": "CORE_PCE",
}
AXES = {"year": "Year-over-year percent change", "month": "Month-over-month percent change"}


def nowcast_clocks(day):
    """Approximate publication; conservative end-of-local-day plus one hour."""
    stamp = pd.Timestamp(day)
    if pd.isna(stamp) or stamp.tzinfo is not None or stamp != stamp.normalize():
        raise ValueError("Naive forecast date required")
    published = (stamp + pd.Timedelta(hours=10)).tz_localize("America/New_York")
    available = (stamp + pd.Timedelta(hours=23, minutes=59, seconds=59)).tz_localize("America/New_York") + pd.Timedelta(
        hours=1
    )
    return published.tz_convert("UTC"), available.tz_convert("UTC")


def parse_cleveland_nowcasts(body, *, frequency, source_url, content_sha256):
    """Parse forecast curves only; display actuals and release annotations are excluded."""
    if frequency not in AXES or not isinstance(body, bytes) or not body:
        raise ValueError("Explicit year/month archive bytes required")
    expected = (
        "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_"
        + frequency
        + ".json?sc_lang=en"
    )
    if source_url != expected or hashlib.sha256(body).hexdigest() != content_sha256:
        raise ValueError("Exact source URL and matching bytes SHA256 required")
    payload = json.loads(body)
    if not isinstance(payload, list) or not payload:
        raise ValueError("Nonempty monthly chart archive required")
    rows = []
    periods = set()
    excluded_actual_series = annotations = 0
    for block in payload:
        chart = block["chart"]
        period = chart.get("subcaption", "")
        if not re.fullmatch(r"\d{4}-(?:[1-9]|1[012])", period) or chart.get("yaxisname") != AXES[frequency]:
            raise ValueError("Exact target month and transformation axis required")
        target = pd.Period(period, freq="M")
        if target in periods:
            raise ValueError("Duplicate target month")
        periods.add(target)
        # The global generation date cannot act as every observation's publication.
        generated = pd.Timestamp(chart["_comment"])
        year = target.year
        previous = None
        dates = []
        for item in block["categories"][0]["category"]:
            if item.get("vline") == "true":
                annotations += 1
                continue
            label = item.get("label", "")
            if not re.fullmatch(r"\d{2}/\d{2}", label):
                raise ValueError("Exact MM/DD daily label required")
            month, day = map(int, label.split("/"))
            if previous is None and month < target.month:
                year += 1
            elif previous is not None and month < previous.month:
                year += 1
            observed = pd.Timestamp(year=year, month=month, day=day)
            if (
                (previous is not None and observed <= previous)
                or observed < target.start_time
                or observed > (target + 6).end_time
                or observed > generated.normalize()
            ):
                raise ValueError("Unambiguous increasing daily target chronology required")
            dates.append(observed)
            previous = observed
        if not dates:
            raise ValueError("Nonempty daily target calendar required")
        datasets = {d["seriesname"]: d for d in block["dataset"]}
        if len(datasets) != len(block["dataset"]) or set(datasets) != set(SERIES) | {"Actual " + s for s in SERIES}:
            raise ValueError("Exact four forecast and four separate display-actual curves required")
        excluded_actual_series += 4
        for name, prefix in SERIES.items():
            values = datasets[name]["data"]
            if len(values) != len(dates):
                raise ValueError("Forecast curve and non-annotation calendar lengths differ")
            for observed, point in zip(dates, values, strict=True):
                tooltip = point.get("tooltext", "").split("{br}")
                if len(tooltip) < 3 or tooltip[1] != observed.strftime("%m/%d"):
                    raise ValueError("Tooltip and category daily positions disagree")
                raw = point.get("value")
                if not isinstance(raw, str) or tooltip[2] != raw:
                    raise ValueError("Exact source string and tooltip value agreement required")
                published, available = nowcast_clocks(observed)
                suffix = "YOY" if frequency == "year" else "MOM"
                series_id = prefix + "_" + suffix
                adjustment = "NSA" if frequency == "year" and prefix in {"CPI", "CORE_CPI"} else "SA"
                rows.append(
                    dict(
                        release_id=series_id + ":" + str(target),
                        series_id=series_id,
                        reference_period=str(target),
                        unit="percent",
                        transformation="YoY" if frequency == "year" else "MoM",
                        seasonal_adjustment=adjustment,
                        value=raw,
                        version_id=str(observed.date()),
                        published_at=published,
                        available_at=available,
                        source_url=source_url,
                        content_sha256=content_sha256,
                        forecast_source_id=SOURCE_ID,
                        forecast_statistic="model_point",
                        forecast_date=observed.strftime("%Y-%m-%d"),
                        value_status="missing" if raw == "" else "known" if pd.notna(_number(raw)) else "invalid",
                        archive_generation_comment=chart["_comment"],
                    )
                )
    return dict(
        forecasts=pd.DataFrame(rows),
        audit=dict(
            target_months=len(periods),
            forecast_states=len(rows),
            excluded_display_actual_curves=excluded_actual_series,
            excluded_release_annotations=annotations,
            source_sha256=content_sha256,
            frequency=frequency,
            historical_first_seen_certified=False,
            market_consensus=False,
            clock_contract="modeled10ET;availablelocaldayend+1h",
        ),
    )


def admit_nowcast_errors(releases, forecasts, *, as_of, max_forecast_age_days=7):
    """Exact initial release minus the latest pre-release model point.

    Blank/invalid latest values invalidate earlier points. Revision rows do not
    replace initial actuals. Source, units, period, transform and SA must match.
    """
    if (
        isinstance(max_forecast_age_days, bool)
        or not isinstance(max_forecast_age_days, int)
        or max_forecast_age_days < 1
    ):
        raise ValueError("Positive forecast maximum age required")
    cutoff = _utc([as_of], "as_of")[0]
    actual = _validate(releases, RELEASE_FIELDS)
    forecast = _validate(forecasts, FORECAST_FIELDS)
    if not actual.release_stage.isin(["initial", "revision"]).all():
        raise ValueError("Explicit initial/revision stages required")
    if not forecast.forecast_source_id.eq(SOURCE_ID).all() or not forecast.forecast_statistic.eq("model_point").all():
        raise ValueError("Only Cleveland Fed model points; not survey consensus")
    if (
        forecast.duplicated(["release_id", "version_id"]).any()
        or forecast.duplicated(["release_id", "available_at"]).any()
    ):
        raise ValueError("Conflicting model point versions or availability clocks")
    initial = actual[actual.release_stage.eq("initial")]
    if initial.duplicated("release_id").any():
        raise ValueError("One immutable initial observation per release required")
    initial = initial[(initial.published_at <= cutoff) & (initial.available_at <= cutoff)]
    rows = []
    for release in initial.sort_values(["available_at", "release_id"]).itertuples(index=False):
        row = {
            name: getattr(release, name) for name in ("release_id", *MEASUREMENT_FIELDS, "published_at", "available_at")
        }
        row.update(
            actual_value=_number(release.value),
            actual_content_sha256=release.content_sha256,
            forecast_value=float("nan"),
            forecast_version_id=None,
            forecast_published_at=pd.NaT,
            forecast_available_at=pd.NaT,
            forecast_source_id=SOURCE_ID,
            forecast_statistic="model_point",
            forecast_content_sha256=None,
            model_error=float("nan"),
            error_known=False,
            status="unknown_no_pre_release_model_point",
        )
        candidates = forecast[
            forecast.release_id.eq(release.release_id)
            & (forecast.published_at < release.published_at)
            & (forecast.available_at < release.published_at)
        ]
        if len(candidates):
            latest = candidates.sort_values("available_at").iloc[-1]
            row.update(
                forecast_value=_number(latest.value),
                forecast_version_id=latest.version_id,
                forecast_published_at=latest.published_at,
                forecast_available_at=latest.available_at,
                forecast_content_sha256=latest.content_sha256,
            )
            mismatches = [field for field in MEASUREMENT_FIELDS if latest[field] != getattr(release, field)]
            if mismatches:
                row["status"] = "unknown_measurement_mismatch:" + ",".join(mismatches)
            elif release.published_at - latest.published_at > pd.Timedelta(days=max_forecast_age_days):
                row["status"] = "unknown_stale_model_point"
            elif pd.isna(row["actual_value"]) or pd.isna(row["forecast_value"]):
                row["status"] = "unknown_nonfinite_actual_or_model"
            else:
                difference = _number(row["actual_value"] - row["forecast_value"])
                if pd.notna(difference):
                    row.update(model_error=difference, error_known=True, status="known_model_error")
                else:
                    row["status"] = "unknown_nonfinite_difference"
        rows.append(row)
    return pd.DataFrame(rows)


def nowcast_error_snapshots(errors, decisions, *, max_reference_age_days=75):
    """Latest CPI target-month paired errors at explicitly supplied decision clocks."""
    if (
        isinstance(max_reference_age_days, bool)
        or not isinstance(max_reference_age_days, int)
        or max_reference_age_days < 1
    ):
        raise ValueError("Positive maximum reference age required")
    required = {
        "release_id",
        "series_id",
        "reference_period",
        "published_at",
        "available_at",
        "error_known",
        "model_error",
    }
    if not required <= set(errors) or not {"decision", "decision_at"} <= set(decisions):
        raise ValueError("Native paired errors and explicit decision clocks required")
    source = errors.copy()
    if source.duplicated("release_id").any() or decisions.duplicated("decision").any():
        raise ValueError("Unique initial releases and decisions required")
    for field in ["published_at", "available_at"]:
        source[field] = _utc(source[field], field)
    if (source.available_at < source.published_at).any():
        raise ValueError("Availability before initial publication")
    wanted = {"CPI_YOY", "CORE_CPI_YOY"}
    source = source[source.series_id.isin(wanted)]
    rows = []
    for decision in decisions.itertuples(index=False):
        cutoff = _utc([decision.decision_at], "decision_at")[0]
        known = source[(source.available_at <= cutoff) & (source.published_at <= cutoff)]
        row = dict(
            decision=decision.decision,
            decision_at=cutoff,
            reference_period=None,
            mean_model_error=float("nan"),
            state_known=False,
            status="unknown_no_initial_cpi",
        )
        if len(known):
            latest = max(pd.Period(value, freq="M") for value in known.reference_period)
            latest_rows = known[known.reference_period.eq(str(latest))]
            row["reference_period"] = str(latest)
            age = (cutoff.tz_convert("America/New_York").date() - latest.end_time.date()).days
            if age < 0 or age > max_reference_age_days:
                row["status"] = "unknown_stale_reference_period"
            elif len(latest_rows) != 2 or set(latest_rows.series_id) != wanted:
                row["status"] = "unknown_latest_pair_incomplete"
            elif not latest_rows.error_known.eq(True).all() or any(
                pd.isna(_number(v)) for v in latest_rows.model_error
            ):
                row["status"] = "unknown_latest_model_error"
            else:
                average = _number(sum(float(v) / 2 for v in latest_rows.model_error))
                if pd.notna(average):
                    row.update(mean_model_error=average, state_known=True, status="known_paired_model_error")
                else:
                    row["status"] = "unknown_nonfinite_mean"
        rows.append(row)
    return pd.DataFrame(rows)
