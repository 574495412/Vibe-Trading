"""Native vintage admission and supporting source arithmetic; no account NAV."""

from copy import deepcopy
import csv
from decimal import Decimal
from io import StringIO
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.alfred_policy_uncertainty import load_epu_vintage_archive, epu_uncertainty_states


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(protocol["parent_prepared"])
    item = deepcopy(parent["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    assert sha(item["bridge"]) == item["bridge_sha256"] and sha(item["base_config"]) == item["base_config_sha256"]
    plan = read(HERE / "download_plan.json")
    receipt = read(HERE / "source_receipt.json")
    path = Path(receipt["raw_path"])
    assert sha(path) == receipt["raw_sha256"]
    assert sha(HERE / "protocol.json") == receipt["protocol_sha256"]
    assert sha(HERE / "download_plan.json") == receipt["download_plan_sha256"]
    vintages = plan["vintage_dates"].split()
    snapshots = load_epu_vintage_archive(path, expected_vintages=vintages,
                                         observation_start=plan["observation_range"][0], observation_end=plan["observation_range"][1])
    clocks = read(protocol["decision_clocks"])
    labels = item["calendars"]["monthly"]["decisions"]
    decisions = pd.DataFrame([dict(decision=day, decision_at=clocks[day]["asof"]) for day in labels])
    assert list(decisions.decision) == [r["decision"] for r in plan["decisions"]]
    states = epu_uncertainty_states(snapshots, decisions)
    # Independent exact decimal calculations from the original CSV text.
    with zipfile.ZipFile(path) as archive:
        csv_name = next(n for n in archive.namelist() if n.endswith(".csv"))
        raw = list(csv.DictReader(StringIO(archive.read(csv_name).decode("utf-8-sig"))))
    by_day = {r["observation_date"]: r for r in raw}
    source_checks = 0
    for state in states.itertuples(index=False):
        column = "USEPUINDXD_" + state.vintage_date.replace("-", "")
        grid = pd.date_range(state.source_window_start, state.source_window_end, freq="D")
        values = [by_day.get(d.strftime("%Y-%m-%d"), {}).get(column, "") for d in grid]
        finite = all(v not in ("", ".") for v in values)
        assert finite == bool(state.state_known), state.decision
        if finite:
            numbers = [Decimal(v) for v in values]
            recent, history = sum(numbers[-30:]) / 30, sum(numbers[:-30]) / 365
            assert abs(state.recent_mean-float(recent)) < 1e-10
            assert abs(state.preceding_mean-float(history)) < 1e-10
            assert state.uncertainty_high == (recent > history)
        source_checks += len(values)
    # Later-vintage revisions and observations after each frozen source window
    # cannot alter any earlier decision. Each comparison is exact.
    for i, row in decisions.iterrows():
        before = epu_uncertainty_states(snapshots, decisions.iloc[[i]])
        vintage = str(pd.Timestamp(row.decision).date() - pd.Timedelta(days=1))
        changed = snapshots.loc[:, snapshots.columns <= vintage].copy()
        window_end = pd.Timestamp(row.decision) - pd.Timedelta(days=7)
        changed.loc[changed.index > window_end] = -999
        pd.testing.assert_frame_equal(before, epu_uncertainty_states(changed, decisions.iloc[[i]]), check_exact=True)
    hot = states.state_known.to_numpy() & states.uncertainty_high.eq(True).to_numpy()
    cool = states.state_known.to_numpy() & states.uncertainty_high.eq(False).to_numpy()
    summary = dict(monthly_decisions=len(states), known_states=int(states.state_known.sum()),
                   hot_states=int(hot.sum()), cool_states=int(cool.sum()), unknown_states=int((~states.state_known).sum()),
                   archive_observation_rows=len(snapshots), exact_historical_vintages=len(snapshots.columns),
                   independently_checked_source_cells=source_checks, future_revision_and_observation_checks=len(states),
                   raw_quotes_stock_scores_eligibility_and_drop1_unchanged=True,
                   common_macro_state_not_cross_sectional_factor=True, native_factor_analysis_calls=0,
                   no_current_revision_fallback=True, independent_oos=False, goal_complete=False)
    save(HERE / "screen_summary.json", summary)
    gate = protocol["minimum_support"]
    if not (summary["known_states"] >= gate["known_decisions_gte"] and summary["hot_states"] >= gate["hot_decisions_gte"] and summary["cool_states"] >= gate["cool_decisions_gte"]):
        states.to_csv(HERE / "runtime/rejected_states.csv", index=False)
        save(HERE / "results.json", dict(status="input_support_rejected", input_verification=summary,
             native_attempts=0, actual_initial_bench_rows=0, goal_complete=False, production_eligible=False))
        print("INPUT_SUPPORT_REJECTED", summary, flush=True)
        return
    schedule = pd.read_csv(item["budget_path"], float_precision="round_trip")
    assert list(schedule.decision) == labels
    schedule["baseline"] = schedule.adaptive
    schedule["epu_switch"] = np.where(hot, .5, np.where(cool, 1., schedule.adaptive))
    schedule["full_control"] = np.where(states.state_known, 1., schedule.adaptive)
    out = HERE / "runtime/inputs_recent"
    out.mkdir(parents=True, exist_ok=False)
    states.to_csv(out / "epu_states.csv", index=False)
    schedule.to_csv(out / "budget_schedule.csv", index=False)
    bridge = out / "data_bridge.yaml"
    bridge.write_bytes(Path(item["bridge"]).read_bytes())
    base = out / "base_config.json"
    base.write_bytes(Path(item["base_config"]).read_bytes())
    save(out / "factor_receipts.json", [])
    item.update(bridge=str(bridge), bridge_sha256=sha(bridge), base_config=str(base), base_config_sha256=sha(base),
                budget_path=str(out / "budget_schedule.csv"), budget_sha256=sha(out / "budget_schedule.csv"), score_policy="baseline")
    dependencies = dict(protocol["inputs"])
    for file in [path, HERE / "download_plan.json", HERE / "source_receipt.json", HERE / "schema_correction.json",
                 out / "epu_states.csv", out / "budget_schedule.csv", ROOT / "agent/backtest/loaders/alfred_policy_uncertainty.py"] + list(HERE.glob("*.py")):
        dependencies[str(file)] = sha(file)
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(out / "prepared.json", dict(cohort="recent", protocol_sha256=sha(HERE / "protocol.json"),
         source_and_input_hashes=dependencies, markets={"US": item}))
    print("PREPARED_EPU_VINTAGE_STATES", summary, flush=True)


if __name__ == "__main__":
    main()
