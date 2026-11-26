from copy import deepcopy
import hashlib
import json

import pandas as pd
import pytest

from backtest.loaders.cleveland_nowcast import (
    SOURCE_ID,
    admit_nowcast_errors,
    nowcast_clocks,
    parse_cleveland_nowcasts,
)


def body(period="2023-12", labels=None):
    labels = labels or ["12/29", "CPI Nov", "01/02"]
    names = ["CPI Inflation", "Core CPI Inflation", "PCE Inflation", "Core PCE Inflation"]
    dates = [v for v in labels if "/" in v]
    return [
        dict(
            chart={"subcaption": period, "yaxisname": "Year-over-year percent change", "_comment": "2024-02-01 00:00"},
            categories=[{"category": [{"label": s, **({"vline": "true"} if "/" not in s else {})} for s in labels]}],
            dataset=[
                {
                    "seriesname": s,
                    "data": [{"value": "3.2", "tooltext": s + "{br}" + day + "{br}3.2{br}"} for day in dates],
                }
                for s in names + ["Actual " + s for s in names]
            ],
        )
    ]


def parse(payload, frequency="year"):
    raw = json.dumps(payload).encode()
    return parse_cleveland_nowcasts(
        raw,
        frequency=frequency,
        source_url="https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_"
        + frequency
        + ".json?sc_lang=en",
        content_sha256=hashlib.sha256(raw).hexdigest(),
    )


def release():
    return dict(
        release_id="CPI_YOY:2023-12",
        series_id="CPI_YOY",
        reference_period="2023-12",
        unit="percent",
        transformation="YoY",
        seasonal_adjustment="NSA",
        value=3.4,
        version_id="initial",
        published_at="2024-01-03T13:30:00Z",
        available_at="2024-01-03T14:30:00Z",
        source_url="https://example.test/bls",
        content_sha256="a" * 64,
        release_stage="initial",
    )


def test_rollover_annotations_actual_exclusion_and_units():
    x = parse(body())
    f = x["forecasts"]
    assert len(f) == 8 and list(f.forecast_date[:2]) == ["2023-12-29", "2024-01-02"]
    assert set(f.forecast_statistic) == {"model_point"} and x["audit"]["excluded_display_actual_curves"] == 4
    assert set(f.loc[f.series_id.eq("CPI_YOY"), "seasonal_adjustment"]) == {"NSA"}
    assert set(f.loc[f.series_id.eq("PCE_YOY"), "seasonal_adjustment"]) == {"SA"}
    changed = body()
    for dataset in changed[0]["dataset"][4:]:
        for point in dataset["data"]:
            point["value"] = "999999"
    pd.testing.assert_frame_equal(
        f.drop(columns="content_sha256"), parse(changed)["forecasts"].drop(columns="content_sha256")
    )


@pytest.mark.parametrize(
    "mutate", ["length", "axis", "duplicate_period", "order", "tooltip", "series", "future", "bad_period"]
)
def test_malformed_archives_reject(mutate):
    x = body()
    if mutate == "length":
        x[0]["dataset"][0]["data"].pop()
    elif mutate == "axis":
        x[0]["chart"]["yaxisname"] = "Quarterly annualized percent change"
    elif mutate == "duplicate_period":
        x += deepcopy(x)
    elif mutate == "order":
        x[0]["categories"][0]["category"][2]["label"] = "12/28"
    elif mutate == "tooltip":
        x[0]["dataset"][0]["data"][0]["tooltext"] = "CPI{br}12/28{br}3.2"
    elif mutate == "series":
        x[0]["dataset"].pop()
    elif mutate == "future":
        x[0]["chart"]["_comment"] = "2023-12-01 00:00"
    elif mutate == "bad_period":
        x[0]["chart"]["subcaption"] = "2023-Q4"
    with pytest.raises(ValueError):
        parse(x)


def test_exact_source_bytes_required():
    with pytest.raises(ValueError):
        parse_cleveland_nowcasts(b"[]", frequency="year", source_url="https://example.test", content_sha256="a" * 64)


def test_monthly_transformation_and_local_dst_clocks():
    x = body()
    x[0]["chart"]["yaxisname"] = "Month-over-month percent change"
    f = parse(x, "month")["forecasts"]
    assert set(f.seasonal_adjustment) == {"SA"} and set(f.transformation) == {"MoM"}
    assert nowcast_clocks("2024-03-08")[0] == pd.Timestamp("2024-03-08T15:00Z")
    assert nowcast_clocks("2024-03-11")[0] == pd.Timestamp("2024-03-11T14:00Z")
    assert nowcast_clocks("2024-03-11")[1] == pd.Timestamp("2024-03-12T04:59:59Z")
    with pytest.raises(ValueError):
        nowcast_clocks("2024-03-11T10:00Z")


def test_pre_release_model_point_and_revisions():
    f = parse(body())["forecasts"]
    r = release()
    revised = dict(
        r,
        release_stage="revision",
        value=99,
        version_id="revision",
        published_at="2024-02-01T13:30Z",
        available_at="2024-02-01T14:30Z",
    )
    x = admit_nowcast_errors(pd.DataFrame([r, revised]), f, as_of="2024-03-01T00:00Z")
    assert len(x) == 1 and x.error_known.iloc[0] and abs(x.model_error.iloc[0] - 0.2) < 1e-12
    assert x.forecast_version_id.iloc[0] == "2024-01-02"
    assert admit_nowcast_errors(pd.DataFrame([r]), f, as_of="2024-01-03T13:31Z").empty


@pytest.mark.parametrize("kind", ["missing", "invalid", "bool", "measurement", "late", "stale"])
def test_unknowns_do_not_rescue_an_older_model_point(kind):
    f = parse(body())["forecasts"]
    r = release()
    ix = f.index[f.release_id.eq(r["release_id"])][-1]
    if kind == "missing":
        f.loc[ix, "value"] = ""
    elif kind == "invalid":
        f.loc[ix, "value"] = "inf"
    elif kind == "bool":
        f.loc[ix, "value"] = True
    elif kind == "measurement":
        f.loc[ix, "seasonal_adjustment"] = "SA"
    elif kind == "late":
        f = f.loc[[ix]].copy()
        f.loc[ix, "available_at"] = pd.Timestamp(r["published_at"])
    elif kind == "stale":
        r["published_at"] = "2024-01-30T13:30Z"
        r["available_at"] = "2024-01-30T14:30Z"
    x = admit_nowcast_errors(pd.DataFrame([r]), f, as_of="2024-02-01T00:00Z")
    assert not x.error_known.iloc[0] and pd.isna(x.model_error.iloc[0])


def test_prefix_future_mutation_and_no_input_mutation():
    f = parse(body())["forecasts"]
    r = pd.DataFrame([release()])
    old = f.copy(deep=True)
    x = admit_nowcast_errors(r, f, as_of="2024-02-01T00:00Z")
    future = f.copy()
    future.version_id += "future"
    future["published_at"] = future["published_at"] + pd.Timedelta(days=3650)
    future["available_at"] = future["available_at"] + pd.Timedelta(days=3650)
    future["value"] = "-999"
    pd.testing.assert_frame_equal(x, admit_nowcast_errors(r, pd.concat([f, future]), as_of="2024-02-01T00:00Z"))
    pd.testing.assert_frame_equal(f, old)
    pd.testing.assert_frame_equal(x, admit_nowcast_errors(r, pd.concat([f, f]), as_of="2024-02-01T00:00Z"))
    conflicting = f.copy()
    conflicting.loc[0, "value"] = "999"
    with pytest.raises(ValueError):
        admit_nowcast_errors(r, pd.concat([f, conflicting]), as_of="2024-02-01T00:00Z")
    f.loc[0, "forecast_statistic"] = "median"
    with pytest.raises(ValueError):
        admit_nowcast_errors(r, f, as_of="2024-02-01T00:00Z")
    assert SOURCE_ID == "CLEVELAND_FED_INFLATION_NOWCAST"


def test_paired_snapshots_latest_unknown_and_missing_never_rescue_older_period():
    from backtest.loaders.cleveland_nowcast import nowcast_error_snapshots

    rows = []
    for month, pub in [("2023-11", "2023-12-12T14:30Z"), ("2023-12", "2024-01-03T14:30Z")]:
        for series in ["CPI_YOY", "CORE_CPI_YOY"]:
            rows.append(
                dict(
                    release_id=series + ":" + month,
                    series_id=series,
                    reference_period=month,
                    published_at=pub,
                    available_at=pub,
                    error_known=True,
                    model_error=0.2,
                )
            )
    errors = pd.DataFrame(rows)
    decisions = pd.DataFrame([dict(decision="2024-01-31", decision_at="2024-01-31T21:05Z")])
    result = nowcast_error_snapshots(errors, decisions)
    assert result.state_known.iloc[0] and result.mean_model_error.iloc[0] == 0.2
    missing = nowcast_error_snapshots(errors.iloc[:-1], decisions)
    assert missing.status.iloc[0] == "unknown_latest_pair_incomplete" and not missing.state_known.iloc[0]
    bad = errors.copy()
    bad.loc[3, "error_known"] = False
    assert nowcast_error_snapshots(bad, decisions).status.iloc[0] == "unknown_latest_model_error"
    bad = errors.copy()
    bad.loc[3, "model_error"] = float("inf")
    assert not nowcast_error_snapshots(bad, decisions).state_known.iloc[0]


def test_paired_snapshots_explicit_clock_staleness_and_future_prefix():
    from backtest.loaders.cleveland_nowcast import nowcast_error_snapshots

    errors = pd.DataFrame(
        [
            dict(
                release_id=s + ":2023-12",
                series_id=s,
                reference_period="2023-12",
                published_at="2024-01-03T13:30Z",
                available_at="2024-01-03T14:30Z",
                error_known=True,
                model_error=-0.1,
            )
            for s in ["CPI_YOY", "CORE_CPI_YOY"]
        ]
    )
    decisions = pd.DataFrame(
        [
            dict(decision="2024-01-02", decision_at="2024-01-02T21:05Z"),
            dict(decision="2024-04-30", decision_at="2024-04-30T20:05Z"),
        ]
    )
    result = nowcast_error_snapshots(errors, decisions)
    assert list(result.status) == ["unknown_no_initial_cpi", "unknown_stale_reference_period"]
    future = errors.copy()
    future["release_id"] = future.release_id.str.replace("2023-12", "2024-12")
    future["reference_period"] = "2024-12"
    future["published_at"] = "2025-01-03T13:30Z"
    future["available_at"] = "2025-01-03T14:30Z"
    pd.testing.assert_frame_equal(result, nowcast_error_snapshots(pd.concat([errors, future]), decisions))
    decisions.loc[0, "decision_at"] = "2024-01-02"
    with pytest.raises(ValueError):
        nowcast_error_snapshots(errors, decisions)
