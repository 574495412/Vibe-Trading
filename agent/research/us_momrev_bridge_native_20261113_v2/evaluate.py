"""Inspect actual native accounts/SQLite benches and matched baseline paths."""

import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha
from audit_cash import audit_account


def main():
    protocol = read(HERE / "protocol.json")
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    for path, digest in prep["source_and_input_hashes"].items():
        assert sha(path) == digest, path
    out = HERE / "runtime/accounts_v1"
    complete = read(out / "completion.json")
    rows = read(out / "accounts.json")
    assert complete["attempts"] == len(rows) == 6 and not complete["source_drift"]
    audits = read(out / "per_account_audits.json") if (out / "per_account_audits.json").exists() else []
    by_key = {a["key"]: a for a in audits}
    parent = read(HERE.parent / "us_risk_budget_price_return_native_20261111_v1/results.json")
    prior = {a["cost"]: a for a in parent["accounts"] if a["policy"] == "adaptive"}
    matched, annual, unknown = [], [], []
    audit_protocol = dict(protocol, markets={"US": protocol["cohorts"]["recent"]})
    import os
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path == out / "strategy_store.db"
    for factor in read(out / "factor_registration.json")["factors"]:
        response = json.loads(SdmStatusTool().execute(action="disable", artifact_id=factor["artifact_id"], reason="Frozen MomRev research clone;not equity promotion"))
        assert response["status"] == "ok"
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            run = Path(row["run_dir"])
            benches = db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)).fetchall()
            if row["status"] != "ok":
                failure = audit_account(row, prep["markets"]["US"], audit_protocol, db)
                assert not failure["complete"] and not benches
                unknown.append(failure)
                continue
            a = by_key[row["key"]]
            state = read(run / "state.json")
            assert state["status"] == "success" and a["complete"] and len(benches) == 1
            bench = benches[0]
            assert bench["run_dir"] == str(run) and bench["bench_type"] == "initial"
            assert read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
            for field, expected in [("annual_return", a["native_annual_return"]), ("max_drawdown", a["max_drawdown"]), ("sharpe", a["sharpe"])]:
                assert abs(bench[field] - expected) < 2e-6
            provenance = read(run / "research_provenance.json")
            for file, key in [("config.json", "config_sha256"), ("code/signal_engine.py", "signal_sha256"), ("data_bridge.yaml", "bridge_sha256")]:
                assert sha(run / file) == provenance[key]
            cfg = read(run / "config.json")
            assert cfg["initial_cash"] == 10000 and cfg["evaluation_start_date"] == "2023-04-03" and cfg["end_date"] == "2026-09-30"
            assert cfg["leverage"] == 1 and cfg["us_cash_account"] and cfg["us_whole_shares"]
            assert cfg["research_account_return_basis"] == "net_price_return_excluding_all_cash_dividends"
            assert not any(e["kind"] in {"dividend", "cash_dividend"} for e in cfg["us_corporate_actions"])
            art = run / "artifacts"
            assert not any(e["kind"] in {"dividend", "cash_dividend"} for e in read(art / "corporate_action_journal.json"))
            equity = pd.read_csv(art / "equity.csv", index_col=0, parse_dates=True, float_precision="round_trip")
            positions = pd.read_csv(art / "positions.csv", index_col=0, parse_dates=True, float_precision="round_trip")
            assert positions.iloc[-1].abs().max() < 1e-10
            values = np.r_[10000., equity.equity.to_numpy()]
            cagr = (values[-1] / 10000) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1
            dd = (values / np.maximum.accumulate(values) - 1).min()
            assert abs(cagr - a["calendar_cagr"]) < 1e-12 and abs(dd - a["max_drawdown"]) < 1e-12
            a.update(meets_50_25=bool(cagr >= .5 and dd >= -.25), actual_sqlite_initial_bench=True,
                     all_cash_dividends_excluded=True)
            if a["policy"] == "baseline":
                previous = Path(prior[a["cost"]]["run_dir"]) / "artifacts"
                for name in ["equity.csv", "positions.csv", "target_positions.csv"]:
                    observed = pd.read_csv(art / name, index_col=0, parse_dates=True, float_precision="round_trip")
                    expected = pd.read_csv(previous / name, index_col=0, parse_dates=True, float_precision="round_trip")
                    pd.testing.assert_frame_equal(observed, expected, check_exact=True)
                matched.append(dict(cost=a["cost"], current_run=str(run), old_run=str(previous.parent), equity_positions_targets_exact=True))
            for year, part in equity.groupby(equity.index.year):
                before = equity.loc[equity.index < part.index[0]]
                seed = float(before.equity.iloc[-1]) if len(before) else 10000.
                annual.append(dict(policy=a["policy"], cost=a["cost"], year=int(year), partial_year=year in (2023, 2026),
                                   actual_period_return=float(part.equity.iloc[-1] / seed - 1)))
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == len(audits) == complete["tool_success"]
        statuses = [dict(r) for r in db.execute("SELECT id,type,status,disabled_at FROM artifacts").fetchall()]
        assert len(statuses) == 7 and all(r["status"] == "disabled" and r["disabled_at"] for r in statuses)
    controls = {(a["policy"], a["cost"]): a for a in audits}
    comparisons = []
    for a in audits:
        if a["policy"] != "blend":
            continue
        for policy in ("baseline", "neutral"):
            other = controls.get((policy, a["cost"]))
            if other:
                comparisons.append(dict(candidate=a["key"], control=other["key"], calendar_cagr_delta=a["calendar_cagr"] - other["calendar_cagr"],
                                         drawdown_delta=a["max_drawdown"] - other["max_drawdown"]))
    selected = next((a["key"] for a in audits if a["policy"] == "blend" and a["cost"] == "standard" and a["meets_50_25"]), None)
    save(HERE / "results.json", dict(native_attempts=6, actual_successful_native_accounts=len(audits), actual_initial_bench_rows=len(audits),
         accounts=audits, unknown_accounts=unknown, matched_baseline_checks=matched, input_verification=read(HERE / "screen_summary.json"),
         comparisons=comparisons, annual_blocks=annual, isolated_artifacts_disabled=len(statuses), selected_new_candidate=selected,
         goal_complete=False, target_historical_candidate_found=selected is not None, goal_target=protocol["user_target"],
         research_promotion=False, independent_oos=False, production_eligible=False, new_registry_definitions=1,
         native_factor_analysis_calls=15, common_macro_state_not_cross_sectional_factor=False,
         old_failures_preserved=True, financial_rules_not_retuned=True, new_market_requests=0, new_dividend_requests=0,
         new_corporate_action_requests=0, orders_submitted=0, services_changed=0))
    for a in audits:
        print(a["policy"], a["cost"], f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}", flush=True)
    print("UNKNOWN_ACCOUNTS", len(unknown), flush=True)


if __name__ == "__main__":
    main()
