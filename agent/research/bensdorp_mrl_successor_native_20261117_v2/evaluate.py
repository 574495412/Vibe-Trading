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
    parent = read(HERE / 'reference_accounts.json')
    prior = {a['cost']: a for a in parent['original_accounts'] if a['policy']=='baseline'}
    matched, annual, unknown = [], [], []
    audit_protocol = dict(protocol, markets={"US": protocol["cohorts"]["recent"]})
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
            if a["policy"] in {'baseline','expanded_baseline'}:
                previous = Path(prior[a["cost"]]["run_dir"]) / "artifacts"
                financial=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json']
                for name in financial:
                    if a['policy']=='baseline' or name not in {'equity.csv','positions.csv','target_positions.csv'}:
                        assert sha(art/name)==sha(previous/name),(a['key'],name)
                    else:
                        observed=pd.read_csv(art/name,index_col=0,float_precision='round_trip')
                        expected=pd.read_csv(previous/name,index_col=0,float_precision='round_trip')
                        if name=='equity.csv':
                            for col in ['equity','ret','drawdown']:
                                pd.testing.assert_series_equal(observed[col],expected[col],check_exact=True)
                        else:
                            pd.testing.assert_frame_equal(observed[expected.columns],expected,check_exact=True)
                            assert observed['PSKY.US'].eq(0).all()
                matched.append(dict(cost=a['cost'],policy=a['policy'],current_run=str(run),old_run=str(previous.parent),original503_financial_path_exact=True,automatic504reference_not_compared=a['policy']=='expanded_baseline'))
            for year, part in equity.groupby(equity.index.year):
                before = equity.loc[equity.index < part.index[0]]
                seed = float(before.equity.iloc[-1]) if len(before) else 10000.
                annual.append(dict(policy=a["policy"], cost=a["cost"], year=int(year), partial_year=year in (2023, 2026),
                                   actual_period_return=float(part.equity.iloc[-1] / seed - 1)))
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == len(audits) == complete["tool_success"]
        statuses = [dict(r) for r in db.execute("SELECT id,type,status,disabled_at FROM artifacts").fetchall()]
        assert len(statuses) == 6 and all(r["status"] == "disabled" and r["disabled_at"] for r in statuses)
    from audit_day_policy import audit as audit_policy
    policy_audits=[audit_policy(a) for a in rows if a['policy']=='mrl_source' and a['status']=='ok']
    save(HERE/'native_day_policy_audit.json',policy_audits)
    full=[a for a in read(HERE.parent/'bensdorp_mrl_native_20261113_v1/results.json')['accounts'] if a['policy']=='full_control']
    controls = {(a['policy'], a['cost']): a for a in audits+full}
    comparisons = []
    for a in audits:
        if a["policy"] != "mrl_source":
            continue
        for policy in ("baseline", "full_control"):
            other = controls.get((policy, a["cost"]))
            if other:
                comparisons.append(dict(candidate=a["key"], control=other["key"], calendar_cagr_delta=a["calendar_cagr"] - other["calendar_cagr"],
                                         drawdown_delta=a["max_drawdown"] - other["max_drawdown"]))
    selected = next((a["key"] for a in audits if a["policy"] == "mrl_source" and a["cost"] == "standard" and a["meets_50_25"]), None)
    save(HERE / "results.json", dict(native_attempts=6, actual_successful_native_accounts=len(audits), actual_initial_bench_rows=len(audits),
         accounts=audits, unknown_accounts=unknown, matched_baseline_checks=matched, input_verification=read(HERE / "input_verification.json"), policy_audits=policy_audits, prior_full_control_read_only=full,
         comparisons=comparisons, annual_blocks=annual, isolated_artifacts_disabled=len(statuses), selected_new_candidate=selected,
         goal_complete=False, target_historical_candidate_found=selected is not None, goal_target=protocol["user_target"],
         research_promotion=False, independent_oos=False, production_eligible=False, new_registry_definitions=0,
         native_factor_analysis_calls=0, common_macro_state_not_cross_sectional_factor=False,
         old_failures_preserved=True, financial_rules_not_retuned=True, new_market_requests=0, new_dividend_requests=0,
         new_corporate_action_requests=0, orders_submitted=0, services_changed=0))
    for path,digest in protocol['original14financial_files_exact'].items(): assert sha(path)==digest,path
    for a in audits:
        print(a["policy"], a["cost"], f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}", flush=True)
    print("UNKNOWN_ACCOUNTS", len(unknown), flush=True)


if __name__ == "__main__":
    main()
