"""Native GPR data admission and supporting arithmetic; no account simulator."""
from copy import deepcopy
from decimal import Decimal
import math
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.gpr_vintages import load_gpr_vintage, gpr_risk_states


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(protocol["parent_prepared"])
    item = deepcopy(parent["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    assert sha(item["bridge"]) == item["bridge_sha256"] and sha(item["base_config"]) == item["base_config_sha256"]
    plan, receipts = read(HERE / "download_plan.json"), read(HERE / "source_receipts.json")
    assert plan["protocol_sha256"] == sha(HERE / "protocol.json")
    snapshots, rejected = {}, []
    for vintage in plan["vintages"]:
        receipt = receipts[vintage]
        assert receipt["protocol_sha256"] == sha(HERE / "protocol.json")
        if receipt.get("status") != 200:
            rejected.append(dict(vintage=vintage, reason=receipt.get("error", str(receipt.get("status")))))
            continue
        path = Path(receipt["path"])
        assert sha(path) == receipt["sha256"]
        try:
            snapshots[vintage] = load_gpr_vintage(path, vintage=vintage, expected_sha256=receipt["sha256"])
        except ValueError as exc:
            rejected.append(dict(vintage=vintage, reason=str(exc)))
    clocks = read(protocol["decision_clocks"])
    labels = item["calendars"]["monthly"]["decisions"]
    decisions = pd.DataFrame([dict(decision=day, decision_at=clocks[day]["asof"]) for day in labels])
    states = gpr_risk_states(snapshots, plan["catalog_vintages"], decisions)
    assert list(states.vintage_date) == [r["vintage"] for r in plan["decisions"]]
    checks = 0
    for row in states.itertuples(index=False):
        if row.state_known:
            grid = pd.date_range(row.window_start, row.window_end, freq="D")
            values = snapshots[row.vintage_date].reindex(grid).GPRD
            numbers = [Decimal.from_float(float(x)) for x in values]
            recent, history = sum(numbers[-30:]) / 30, sum(numbers[:-30]) / 365
            assert abs(row.recent_mean - float(recent)) < 1e-10
            assert abs(row.preceding_mean - float(history)) < 1e-10
            assert row.risk_high == (recent > history)
            checks += 395
    # Later versions and data on/after the vintage date cannot affect a decision.
    for i, row in decisions.iterrows():
        before = gpr_risk_states(snapshots, plan["catalog_vintages"], decisions.iloc[[i]])
        selected = before.vintage_date.iloc[0]
        changed = {v: f.copy() for v, f in snapshots.items() if v <= selected}
        for v, frame in changed.items():
            frame.loc[frame.index >= pd.Timestamp(selected)] = -999
        catalog = [v for v in plan["catalog_vintages"] if v <= selected]
        pd.testing.assert_frame_equal(before, gpr_risk_states(changed, catalog, decisions.iloc[[i]]), check_exact=True)
    hot = states.state_known.to_numpy() & states.risk_high.eq(True).to_numpy()
    cool = states.state_known.to_numpy() & states.risk_high.eq(False).to_numpy()
    summary = dict(monthly_decisions=len(states), known_states=int(states.state_known.sum()),
                   hot_states=int(hot.sum()), cool_states=int(cool.sum()), unknown_states=int((~states.state_known).sum()),
                   exact_historical_vintages=len(snapshots), rejected_sources=rejected,
                   independently_checked_source_cells=checks, future_revision_and_observation_checks=len(states),
                   raw_quotes_stock_scores_eligibility_and_drop1_unchanged=True,
                   common_macro_state_not_cross_sectional_factor=True, native_factor_analysis_calls=0,
                   no_current_revision_fallback=True, independent_oos=False, goal_complete=False)
    save(HERE / "screen_summary.json", summary)
    gate = protocol["minimum_support"]
    if not (summary["known_states"] >= gate["known_decisions_gte"] and summary["hot_states"] >= gate["hot_decisions_gte"] and summary["cool_states"] >= gate["cool_decisions_gte"]):
        states.to_csv(HERE / "rejected_states.csv", index=False)
        save(HERE / "results.json", dict(status="input_support_rejected", input_verification=summary,
             native_attempts=0, actual_initial_bench_rows=0, goal_complete=False, production_eligible=False))
        print("INPUT_SUPPORT_REJECTED", summary, flush=True)
        return
    schedule = pd.read_csv(item["budget_path"], float_precision="round_trip")
    assert list(schedule.decision) == labels
    schedule["baseline"] = schedule.adaptive
    schedule["gpr_switch"] = np.where(hot, .5, np.where(cool, 1., schedule.adaptive))
    schedule["full_control"] = np.where(states.state_known, 1., schedule.adaptive)
    out = HERE / "runtime/inputs_recent"
    out.mkdir(parents=True, exist_ok=False)
    states.to_csv(out / "gpr_states.csv", index=False)
    schedule.to_csv(out / "budget_schedule.csv", index=False)
    bridge, base = out / "data_bridge.yaml", out / "base_config.json"
    bridge.write_bytes(Path(item["bridge"]).read_bytes())
    base.write_bytes(Path(item["base_config"]).read_bytes())
    save(out / "factor_receipts.json", [])
    item.update(bridge=str(bridge), bridge_sha256=sha(bridge), base_config=str(base), base_config_sha256=sha(base),
                budget_path=str(out / "budget_schedule.csv"), budget_sha256=sha(out / "budget_schedule.csv"), score_policy="baseline")
    dependencies = dict(protocol["inputs"])
    sources = [Path(r["path"]) for r in receipts.values() if "path" in r]
    for file in sources + [HERE / "download_plan.json", HERE / "source_receipts.json", out / "gpr_states.csv",
                           out / "budget_schedule.csv", ROOT / "agent/backtest/loaders/gpr_vintages.py"] + list(HERE.glob("*.py")):
        dependencies[str(file)] = sha(file)
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(out / "prepared.json", dict(cohort="recent", protocol_sha256=sha(HERE / "protocol.json"),
         source_and_input_hashes=dependencies, markets={"US": item}))
    print("PREPARED_GPR_STATES", summary, flush=True)


if __name__ == "__main__":
    main()
