"""Reconcile cached BLS inputs and demonstrate the missing-consensus boundary.

No source downloads, fabricated expectations, factor selection or account NAV.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd

from backtest.loaders.bls_releases import parse_bls_release
from backtest.loaders.macro_surprises import FORECAST_FIELDS, admit_macro_surprises

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]
PARENT = HERE.parent / "bls_macro_state_repair_native_20261112_v1"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    assert not (HERE / "results.json").exists(), "Completed checkpoint is immutable"
    protocol = json.loads((HERE / "protocol.json").read_text())
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    repair = json.loads((PARENT / "results.json").read_text())
    assert repair["repaired_native_replay_verified"] and repair["old_source_rejection_retained"]
    capture = json.loads((PARENT / "capture_progress.json").read_text())
    receipts = {r["url"]: r for r in capture["receipts"] if r["status"] == 200}
    assert capture["source_capture_complete"] and len(receipts) == 112
    parsed = []
    for receipt in receipts.values():
        assert sha(receipt["path"]) == receipt["sha256"]
        parsed.extend(parse_bls_release(
            Path(receipt["path"]).read_text(), receipt["kind"], receipt["url"], receipt["sha256"],
            latency_hours=1,
        ))
    original = pd.read_csv(protocol["actual_values_path"], dtype=str, keep_default_na=False)
    expected = pd.DataFrame(parsed)
    keys = ["series_id", "reference_period"]
    assert len(original) == len(expected) == 168 and not original.duplicated(keys).any()
    expected = expected.set_index(keys).sort_index()
    observed = original.set_index(keys).sort_index()
    pd.testing.assert_frame_equal(expected.astype(str), observed, check_exact=True)

    # This is explicit metadata for the already parsed BLS measurements, not
    # an inferred statistical transformation of observed values.
    actuals = original.copy()
    actuals["release_id"] = actuals.series_id + ":" + actuals.reference_period
    actuals["transformation"] = actuals.series_id.map(protocol["series_transformations"])
    actuals["seasonal_adjustment"] = actuals.series_id.map(protocol["series_adjustments"])
    assert actuals.transformation.notna().all() and actuals.seasonal_adjustment.notna().all()
    actuals["release_stage"] = "initial"
    forecasts = pd.DataFrame(columns=FORECAST_FIELDS)
    inputs = dict(forecast_source_id="UNSUPPLIED_HISTORICAL_CONSENSUS", forecast_statistic="median")
    output = admit_macro_surprises(actuals, forecasts, as_of=protocol["as_of"], **inputs)
    assert len(output) == 168 and not output.surprise_known.any() and output.surprise.isna().all()
    assert output.status.eq("unknown_no_pre_release_forecast").all()
    assert output.forecast_value.isna().all() and output.forecast_version_id.isna().all()

    # Check the native input prefix against a source-only availability filter.
    cutoff = pd.Timestamp("2024-03-12T13:29:59Z")
    earlier = admit_macro_surprises(actuals, forecasts, as_of=cutoff, **inputs)
    eligible = pd.to_datetime(actuals.available_at, utc=True) <= cutoff
    assert set(earlier.release_id) == set(actuals.loc[eligible, "release_id"])
    changed = actuals.copy()
    changed.loc[~eligible, "value"] = "-999999"
    pd.testing.assert_frame_equal(
        earlier, admit_macro_surprises(changed, forecasts, as_of=cutoff, **inputs), check_exact=True,
    )
    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=False)
    actuals.to_csv(runtime / "initial_release_contract.csv", index=False)
    forecasts.to_csv(runtime / "consensus_schema_EMPTY.csv", index=False)
    output.to_csv(runtime / "surprise_admission.csv", index=False)
    result = dict(
        stage="native_input_admission_only", completed_at=datetime.now(timezone.utc).isoformat(),
        native_owner="backtest.loaders.macro_surprises.admit_macro_surprises",
        cached_original_release_documents=len(receipts), actual_measurements=len(original),
        series_counts=original.series_id.value_counts().to_dict(),
        reference_period_bounds=[original.reference_period.min(), original.reference_period.max()],
        original_parser_and_cached_value_rows_exact=True, historical_consensus_rows=0,
        admitted_surprises=int(output.surprise_known.sum()),
        explicit_unknown_surprises=int(output.surprise.isna().sum()),
        future_value_mutation_prefix_exact=True, prefix_admitted_actuals=len(earlier),
        native_factor_analysis_calls=0, new_factors=0, new_native_accounts=0, new_native_benches=0,
        unchanged_prior_macro_results=str(HERE.parent / "macro_news_research_summary_20261112_v1/summary.json"),
        source_bytes_rechecked=len(receipts), first_seen_certified=False,
        historical_consensus_feed_certified=False, new_dataset_requests=0,
        new_dividend_requests=0, new_corporate_action_requests=0,
        goal_complete=False, production_eligible=False, orders_submitted=0, services_changed=0,
        remaining=[
            "Timestamped historical forecast snapshots for the exact release/measurement/statistic",
            "Historical availability/vintage and provider coverage evidence",
            "Freeze a separately justified score or exposure hypothesis before economic results",
            "Native Registry/factor_analysis if proposing stock-level factors; common macro signals have no cross-sectional IC",
            "Actual native SignalEngine/backtest/SQLite bench and matched account controls",
        ],
    )
    save(HERE / "results.json", result)
    files = [HERE / "protocol.json", HERE / "audit_inputs.py", HERE / "results.json",
             HERE / "protocol_v0_rejected_input.json", HERE / "audit_inputs_v0_rejected_input.py",
             HERE / "input_rejection.json"]
    files.extend(runtime.iterdir())
    files.extend(Path(p) for p in protocol["inputs"])
    files.extend(Path(r["path"]) for r in receipts.values())
    save(HERE / "evidence_manifest.json", {str(p.resolve()): sha(p) for p in files})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
