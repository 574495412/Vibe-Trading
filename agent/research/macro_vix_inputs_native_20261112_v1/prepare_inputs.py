"""Prepare native inputs and independently reconcile raw source/clock cells.

No independent trading account, signal optimization or return inference.
"""
import csv
from datetime import datetime, time, timezone
import hashlib
import io
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import cboe_vix_session_inputs, vix_inputs_at_open

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]
RECEIPTS = HERE.parent / "us_connors_vix_native_20261112_v1/source_receipts.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def main():
    protocol = json.loads((HERE / "protocol.json").read_text())
    assert not (HERE / "results.json").exists(), "Keep completed checkpoint immutable"
    receipts = json.loads(RECEIPTS.read_text())
    receipt = next(r for r in receipts if Path(r["path"]).name == "VIX_History.csv")
    source = Path(receipt["path"])
    assert receipt["status"] == 200 and sha(source) == receipt["sha256"]
    # Verify every referenced captured source, including methodology; do not
    # turn a source URL or a successful HTTP status into an evidence substitute.
    for item in receipts:
        assert item["status"] == 200 and sha(item["path"]) == item["sha256"]
    calendar = xcals.get_calendar("XNYS", start="2019-12-01", end="2026-10-15")
    sessions = calendar.sessions_in_range(protocol["input_start"], protocol["input_end"])
    executions = calendar.sessions_in_range(protocol["execution_start"], protocol["execution_end"])
    body = source.read_bytes()
    prepared = cboe_vix_session_inputs(body, sessions, source_sha256=receipt["sha256"])
    daily = prepared["data"]
    aligned = vix_inputs_at_open(daily, executions)
    assert prepared["audit"]["missing_sessions"] == 0
    assert prepared["audit"]["invalid_selected_sessions"] == 0
    assert aligned.observation_known.all()

    # Scalar CSV/zoneinfo reconciliation does not call the implementation's
    # numeric, previous-session or availability helpers.
    raw = {datetime.strptime(r["DATE"], "%m/%d/%Y").date(): r
           for r in csv.DictReader(io.StringIO(body.decode("utf-8")))}
    ny = ZoneInfo("America/New_York")
    scalar_values = 0
    scalar_clocks = 0
    for i, label in enumerate(sessions):
        row = raw[label.date()]
        for name in ("open", "high", "low", "close"):
            assert daily.loc[label, "vix_" + name] == float(row[name.upper()])
            scalar_values += 1
        stamp = datetime.combine(label.date(), time(17, 15), ny).astimezone(timezone.utc)
        assert daily.loc[label, "available_at"] == stamp
        scalar_clocks += 1
        if i:
            previous = float(raw[sessions[i - 1].date()]["CLOSE"])
            assert daily.loc[label, "vix_previous_close"] == previous
            assert daily.loc[label, "vix_change1"] == float(row["CLOSE"]) / previous - 1
            scalar_values += 2
    session_positions = {day: i for i, day in enumerate(sessions)}
    for label in executions:
        prior = sessions[session_positions[label] - 1]
        assert aligned.loc[label, "source_session"] == prior
        for name in ("open", "high", "low", "close"):
            assert aligned.loc[label, "vix_" + name] == float(raw[prior.date()][name.upper()])
            scalar_values += 1
        expected_open = datetime.combine(label.date(), time(9, 30), ny).astimezone(timezone.utc)
        assert aligned.loc[label, "execution_at"] == expected_open
        assert aligned.loc[label, "available_at"] < expected_open
        scalar_clocks += 1

    # Prefix and future-value checks retain calendar labels; only the source
    # hash changes. These are input causality checks, not investment validation.
    cutoff = pd.Timestamp("2024-03-11")
    prefix_executions = executions[executions <= cutoff]
    prefix = vix_inputs_at_open(daily.loc[:cutoff], prefix_executions)
    pd.testing.assert_frame_equal(aligned.loc[:cutoff], prefix, check_exact=True)
    changed = daily.copy(deep=True)
    changed.loc[changed.index >= cutoff, ["vix_open", "vix_high", "vix_low", "vix_close"]] *= 99
    altered = vix_inputs_at_open(changed, prefix_executions)
    pd.testing.assert_frame_equal(prefix, altered, check_exact=True)

    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=True)
    daily.to_csv(runtime / "vix_session_inputs.csv", index_label="date")
    aligned.to_csv(runtime / "vix_at_execution_open.csv", index_label="date")
    result = dict(
        stage="native_input_checkpoint_only", native_owner="backtest.loaders.cboe_vix",
        audit=prepared["audit"], execution_sessions=len(executions),
        admitted_execution_sessions=int(aligned.observation_known.sum()),
        scalar_value_checks=scalar_values, scalar_clock_checks=scalar_clocks,
        exact_prefix_and_future_mutation_checks=True,
        native_factor_analysis_calls=0, native_accounts=0, native_benches=0,
        new_profit_claim=False, goal_complete=False, production_eligible=False,
        orders_submitted=0, services_changed=0,
        previous_macro_news_summary=str(HERE.parent / "macro_news_research_summary_20261112_v1/summary.json"),
        remaining=["Registry/predictive diagnostics if new factors are proposed",
                   "Freeze published VIX entry/exit policy and comparable controls",
                   "Supported SignalEngine and actual native accounts/bench records",
                   "Historical first-seen and independent validation remain uncertified"])
    save(HERE / "results.json", result)
    files = [HERE / "protocol.json", HERE / "prepare_inputs.py", HERE / "results.json",
             AGENT / "backtest/loaders/cboe_vix.py", AGENT / "tests/test_cboe_vix.py",
             runtime / "vix_session_inputs.csv", runtime / "vix_at_execution_open.csv", RECEIPTS]
    files.extend(Path(r["path"]) for r in receipts)
    save(HERE / "evidence_manifest.json", {str(p): sha(p) for p in files})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
