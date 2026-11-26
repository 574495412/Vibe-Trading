"""Source-admitted model points and independent raw-tooltip reconciliation."""

from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.loaders.cleveland_nowcast import parse_cleveland_nowcasts, admit_nowcast_errors

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def main():
    protocol = read(HERE / "protocol.json")
    for name, digest in protocol["inputs"].items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
    out = HERE / "runtime/admitted"
    out.mkdir(exist_ok=False)
    frames = {}
    audits = []
    scalar_cells = 0
    for receipt in read(HERE / "runtime/reference/data_receipts.json"):
        kind = "year" if "nowcast_year" in receipt["url"] else "month"
        body = Path(receipt["path"]).read_bytes()
        parsed = parse_cleveland_nowcasts(
            body, frequency=kind, source_url=receipt["url"], content_sha256=receipt["sha256"]
        )
        frame = parsed["forecasts"]
        frames[kind] = frame
        audits.append(parsed["audit"])
        # Independent tooltip date/value walk: no category zip and no owner date resolver.
        expected = {}
        for chart in json.loads(body):
            period = chart["chart"]["subcaption"]
            year, month = map(int, period.split("-"))
            for series in chart["dataset"]:
                if series["seriesname"].startswith("Actual "):
                    continue
                for point in series["data"]:
                    bits = point["tooltext"].split("{br}")
                    mm, dd = map(int, bits[1].split("/"))
                    observed = datetime(year + (mm < month), mm, dd).strftime("%Y-%m-%d")
                    key = (pd.Period(period, freq="M").strftime("%Y-%m"), series["seriesname"], observed)
                    assert key not in expected
                    expected[key] = bits[2]
        prefix = {
            "CPI": "CPI Inflation",
            "CORE_CPI": "Core CPI Inflation",
            "PCE": "PCE Inflation",
            "CORE_PCE": "Core PCE Inflation",
        }
        for row in frame.itertuples(index=False):
            key = row.reference_period, prefix[row.series_id.rsplit("_", 1)[0]], row.forecast_date
            assert expected.pop(key) == row.value
            day = pd.Timestamp(row.forecast_date)
            expected_published = (day + pd.Timedelta(hours=10)).tz_localize("America/New_York").tz_convert("UTC")
            expected_available = (day + pd.Timedelta(hours=23, minutes=59, seconds=59)).tz_localize(
                "America/New_York"
            ).tz_convert("UTC") + pd.Timedelta(hours=1)
            assert row.published_at == expected_published and row.available_at == expected_available
            scalar_cells += 1
        assert not expected
        frame.to_csv(out / ("forecasts_" + kind + ".csv"), index=False)
    releases = pd.read_csv(protocol["initial_release_contract"], keep_default_na=False)
    releases = releases[releases.series_id.isin(["CPI_YOY", "CORE_CPI_YOY"])]
    errors = admit_nowcast_errors(releases, frames["year"], as_of="2026-09-30T23:59:59Z")
    assert len(errors) == len(releases) == 112
    independent_errors = 0
    for row in errors.itertuples(index=False):
        group = frames["year"][frames["year"].release_id.eq(row.release_id)]
        candidates = [
            r
            for r in group.to_dict("records")
            if r["published_at"] < row.published_at and r["available_at"] < row.published_at
        ]
        latest = max(candidates, key=lambda r: r["available_at"]) if candidates else None
        if latest is None:
            assert not row.error_known
            continue
        raw = latest["value"]
        value = float(raw) if raw else np.nan
        valid = np.isfinite(value) and (row.published_at - latest["published_at"]).total_seconds() <= 7 * 86400
        valid &= all(
            latest[k] == getattr(row, k)
            for k in ["series_id", "reference_period", "unit", "transformation", "seasonal_adjustment"]
        )
        assert bool(row.error_known) == bool(valid)
        if valid:
            assert abs(row.model_error - (row.actual_value - value)) < 1e-12
            independent_errors += 1
    cutoff = pd.Timestamp("2024-12-31T23:59:59Z")
    prefix = admit_nowcast_errors(releases, frames["year"], as_of=cutoff)
    changed = frames["year"].copy()
    changed.loc[changed.available_at > cutoff, "value"] = "-9999"
    pd.testing.assert_frame_equal(prefix, admit_nowcast_errors(releases, changed, as_of=cutoff), check_exact=True)
    pd.testing.assert_frame_equal(
        prefix,
        admit_nowcast_errors(releases, frames["year"][frames["year"].available_at <= cutoff], as_of=cutoff),
        check_exact=True,
    )
    errors.to_csv(out / "initial_cpi_model_errors.csv", index=False)
    result = dict(
        stage="native_model_input_only",
        source_audits=audits,
        independent_raw_tooltip_states=scalar_cells,
        initial_actuals=len(releases),
        known_model_errors=int(errors.error_known.sum()),
        unknown_model_errors=int((~errors.error_known).sum()),
        status_counts=dict(Counter(errors.status)),
        independent_error_checks=independent_errors,
        future_point_mutation_and_deletion_exact=True,
        prefix_initial_actuals=len(prefix),
        forecasts_are_not_market_consensus=True,
        consensus_gap_unchanged=True,
        new_factor_analysis=0,
        new_accounts=0,
        new_benches=0,
        historical_first_seen_certified=False,
        goal_complete=False,
        production_eligible=False,
        new_market_requests=0,
        new_dividend_requests=0,
        new_corporate_action_requests=0,
    )
    (HERE / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        "VERIFIED_CLEVELAND_MODEL_INPUTS",
        scalar_cells,
        "raw states;",
        int(errors.error_known.sum()),
        "known errors;",
        int((~errors.error_known).sum()),
        "UNKNOWN",
    )


if __name__ == "__main__":
    main()
