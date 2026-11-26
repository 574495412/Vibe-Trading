"""Native liquidity-source coverage and availability audit, without scores."""
from datetime import datetime, timezone
from decimal import Decimal
import csv
import hashlib
import json
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.pastor_stambaugh import read_liquidity_author_file, liquidity_window_admission

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    plan = read(HERE / "readiness_protocol.json")
    for path, digest in plan["hashes"].items():
        assert sha(path) == digest, path
    source_file = HERE / "references/liquidity_author.txt"
    source = read_liquidity_author_file(source_file, expected_sha256=sha(source_file))
    prepared = read(plan["parent_prepared"])
    dates = pd.DatetimeIndex(prepared["markets"]["US"]["calendars"]["monthly"]["decisions"])
    assert len(dates) == 42 and dates[0] == pd.Timestamp("2023-03-31") and dates[-1] == pd.Timestamp("2026-08-31")
    cal = xcals.get_calendar("XNYS", start="2023-01-01", end="2026-10-01")
    states = []
    for day in dates:
        clock = cal.schedule.at[day, "close"]
        state = liquidity_window_admission(source, decision_month=day.to_period("M"), asof=clock, available_at=None)
        assert state.pop("window") is None
        state.update(decision_day=str(day.date()), decision_close=clock.isoformat())
        states.append(state)
    raw_rows = [line.split() for line in source_file.read_text().splitlines() if line.strip() and not line.startswith("%")]
    assert len(raw_rows) == len(source["monthly"])
    checked = 0
    for row in raw_rows:
        month = pd.Period(datetime.strptime(row[0], "%Y%m"), freq="M")
        for column, token in zip(source["monthly"].columns, row[1:], strict=True):
            observed = source["monthly"].at[month, column]
            if Decimal(token) == -99:
                assert pd.isna(observed)
            else:
                assert Decimal(str(observed)) == Decimal(token), (month, column, observed, token)
            checked += 1
    observed = sum(s["input_observation_coverage_sufficient"] for s in states)
    known = sum(s["status"] == "KNOWN_INPUT_ONLY" for s in states)
    assert observed == 34 and known == 0
    metadata_path = ROOT / "agent/research/equity_factor_learning_20261106_v1/sources/OpenSourceAP__CrossSection/SignalDoc.csv"
    with metadata_path.open() as stream:
        metadata = [r for r in csv.DictReader(stream) if r["Acronym"] == "BetaLiquidityPS"]
    assert len(metadata) == 1 and metadata[0]["Sign"] == "1.0"
    save(HERE / "source_metadata.json", dict(path=str(metadata_path), sha256=sha(metadata_path), rows=metadata))
    result = dict(
        checked_at=datetime.now(timezone.utc).isoformat(), status="source_input_admission_rejected",
        monthly_source_rows=len(raw_rows), independent_source_numeric_cells_checked=checked,
        source_start=str(source["monthly"].index[0]), source_end=source["declared_through"],
        source_units=source["source_units"], monthly_decisions=42,
        exact_observation_coverage_decisions=observed, missing_exact_observation_decisions=[s["decision_day"] for s in states if not s["exact_observation_month_present"]],
        historically_admitted_input_decisions=known, historical_first_seen_certified=False,
        decision_states=states, stock_quotes_or_returns_read=0, stock_betas_computed=0,
        new_registry_definitions=0, native_factor_analysis_calls=0, native_accounts=0, actual_initial_benches=0,
        old_file_not_carried_forward=True, no_traded_factor_substitution=True,
        frozen_source_sign=1, source_window_observations=60, source_minimum_joint_observations=36,
        source_reference_not_original_paper_replication=True, goal_complete=False,
        new_dividend_requests=0, new_corporate_action_requests=0, orders_submitted=0, services_changed=0,
    )
    save(HERE / "results.json", result)
    print("LIQUIDITY_INPUT_REJECTED", len(raw_rows), "months;", checked, "cells;34of42observationmonths;0historicallyadmitted;0accounts")


if __name__ == "__main__":
    main()
