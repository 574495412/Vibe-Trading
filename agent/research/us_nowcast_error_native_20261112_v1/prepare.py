"""Common macro forecast-error states; original stock scores and native quotes."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.cleveland_nowcast import nowcast_error_snapshots


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(protocol["parent_prepared"])
    item = deepcopy(parent["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    assert sha(item["bridge"]) == item["bridge_sha256"] and sha(item["base_config"]) == item["base_config_sha256"]
    source = Path(protocol["input_study"])
    errors_path = source / "runtime/admitted/initial_cpi_model_errors.csv"
    errors = pd.read_csv(errors_path)
    labels = item["calendars"]["monthly"]["decisions"]
    clocks_path = HERE.parent / "financial_factor_expansion_20261105_v1/formation/decisions.json"
    clocks = read(clocks_path)
    decisions = pd.DataFrame([dict(decision=day, decision_at=clocks[day]["asof"]) for day in labels])
    states = nowcast_error_snapshots(
        errors, decisions, max_reference_age_days=protocol["parameters"]["max_reference_age_days"]
    )
    pivot = pd.Timestamp(decisions.decision_at.iloc[21])
    earlier = decisions[pd.to_datetime(decisions.decision_at, utc=True) <= pivot]
    expected = nowcast_error_snapshots(errors, earlier)
    changed = errors.copy()
    changed.loc[pd.to_datetime(changed.available_at, utc=True) > pivot, "model_error"] *= -999
    pd.testing.assert_frame_equal(expected, nowcast_error_snapshots(changed, earlier), check_exact=True)
    pd.testing.assert_frame_equal(
        expected,
        nowcast_error_snapshots(errors[pd.to_datetime(errors.available_at, utc=True) <= pivot], earlier),
        check_exact=True,
    )
    # Independent paired scalar state check; do not reuse the native aggregator.
    scalar = []
    for row in decisions.itertuples(index=False):
        cutoff = pd.Timestamp(row.decision_at)
        eligible = [
            r
            for r in errors.to_dict("records")
            if pd.Timestamp(r["published_at"]) <= cutoff and pd.Timestamp(r["available_at"]) <= cutoff
        ]
        latest = max((r["reference_period"] for r in eligible), default=None)
        pair = [r for r in eligible if r["reference_period"] == latest]
        valid = (
            len(pair) == 2
            and {r["series_id"] for r in pair} == {"CPI_YOY", "CORE_CPI_YOY"}
            and all(r["error_known"] and np.isfinite(r["model_error"]) for r in pair)
        )
        if latest is not None:
            age = (cutoff.tz_convert("America/New_York").date() - pd.Period(latest, freq="M").end_time.date()).days
            valid &= 0 <= age <= 75
        scalar.append(dict(known=valid, value=sum(float(r["model_error"]) for r in pair) / 2 if valid else np.nan))
    for actual, expected in zip(states.itertuples(index=False), scalar, strict=True):
        assert bool(actual.state_known) == bool(expected["known"])
        if expected["known"]:
            assert abs(actual.mean_model_error - expected["value"]) < 1e-12
    schedule = pd.read_csv(item["budget_path"], float_precision="round_trip")
    assert list(schedule.decision) == labels and len(schedule) == len(states)
    hot = states.state_known.to_numpy() & states.mean_model_error.gt(0).to_numpy()
    cool = states.state_known.to_numpy() & states.mean_model_error.le(0).to_numpy()
    schedule["baseline"] = schedule.adaptive
    schedule["nowcast_cap"] = np.where(hot, np.minimum(schedule.adaptive, 0.5), schedule.adaptive)
    schedule["nowcast_switch"] = np.where(hot, 0.5, np.where(cool, 1.0, schedule.adaptive))
    schedule["full_control"] = 1.0
    out = HERE / "runtime/inputs_recent"
    out.mkdir(parents=True, exist_ok=False)
    states.to_csv(out / "model_error_states.csv", index=False)
    schedule.to_csv(out / "budget_schedule.csv", index=False)
    bridge = out / "data_bridge.yaml"
    bridge.write_bytes(Path(item["bridge"]).read_bytes())
    base = out / "base_config.json"
    base.write_bytes(Path(item["base_config"]).read_bytes())
    save(out / "factor_receipts.json", [])
    item.update(
        bridge=str(bridge),
        bridge_sha256=sha(bridge),
        base_config=str(base),
        base_config_sha256=sha(base),
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        score_policy="baseline",
    )
    dependencies = dict(protocol["inputs"])
    dependencies.update(
        {
            str(path): sha(path)
            for path in [
                errors_path,
                source / "results.json",
                source / "protocol.json",
                clocks_path,
                out / "model_error_states.csv",
                out / "budget_schedule.csv",
                ROOT / "agent/backtest/loaders/cleveland_nowcast.py",
                ROOT / "agent/backtest/loaders/macro_surprises.py",
            ]
            + list(HERE.glob("*.py"))
        }
    )
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(
        out / "prepared.json",
        dict(
            cohort="recent",
            protocol_sha256=sha(HERE / "protocol.json"),
            source_and_input_hashes=dependencies,
            markets={"US": item},
        ),
    )
    save(
        HERE / "screen_summary.json",
        dict(
            common_macro_state_not_cross_sectional_factor=True,
            native_factor_analysis_calls=0,
            monthly_decisions=len(states),
            known_states=int(states.state_known.sum()),
            hot_states=int(hot.sum()),
            cool_states=int(cool.sum()),
            unknown_states=int((~states.state_known).sum()),
            native_snapshot_and_independent_scalar_checks=len(states),
            raw_quotes_stock_scores_masks_and_replacement_rule_unchanged=True,
            future_error_mutation_and_deletion_exact=True,
            forecast_is_not_market_consensus=True,
            goal_complete=False,
        ),
    )
    print(
        "PREPARED_NOWCAST_ERROR_STATES",
        int(hot.sum()),
        "hot",
        int(cool.sum()),
        "cool",
        int((~states.state_known).sum()),
        "UNKNOWN",
    )


if __name__ == "__main__":
    main()
