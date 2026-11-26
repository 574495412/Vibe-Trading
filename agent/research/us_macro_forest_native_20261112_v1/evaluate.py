"""Read actual native states/benches;keep failed direct-model returns UNKNOWN."""

from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def main():
    batches = [HERE / "runtime/accounts_v1", HERE / "runtime/accounts_remaining_v1"]
    assert read(batches[1] / "completion.json")["attempts"] == 1
    assert read(HERE / "initial_batch_reconciliation.json")["original_runner_exit"] == 1
    rows = [r for b in batches for r in read(b / "accounts.json")]
    assert len(rows) == 8 and len({r["key"] for r in rows}) == 8
    audits = read(batches[0] / "per_account_audits_reconciled.json") + read(batches[1] / "per_account_audits.json")
    original = read(HERE.parent / "us_risk_budget_price_return_native_20261111_v1/results.json")
    old = {r["cost"]: r for r in original["accounts"] if r["policy"] == "adaptive"}
    completed = []
    unknown = []
    controls = []
    bench_count = 0
    for batch in batches:
        with sqlite3.connect((batch / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
            for a in [x for x in audits if Path(x["run_dir"]).is_relative_to(batch)]:
                run = Path(a["run_dir"])
                receipt = read(run / "backtest_tool_receipt.json")
                state = read(run / "state.json")
                bench = db.execute(
                    "SELECT run_dir,bench_type,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?",
                    (a["artifact_id"],),
                ).fetchall()
                if not a["complete"]:
                    assert (
                        state["status"] in {"failed", "failure"}
                        and not bench
                        and receipt["bench_record"]["status"] == "skipped"
                    )
                    assert "UNRESOLVED_MATERIAL_ACTION:WDC.US:2025-02-24" in receipt.get("stderr", "") + receipt.get(
                        "stdout", ""
                    )
                    unknown.append(
                        dict(
                            **{k:v for k,v in a.items() if k not in {"calendar_cagr","max_drawdown","meets_50_25","return_evidence","new_corporate_action_data_requested"}},
                            calendar_cagr=None,
                            max_drawdown=None,
                            meets_50_25=None,
                            return_evidence="UNKNOWN_FULL_WINDOW",
                            new_corporate_action_data_requested=False,
                        )
                    )
                    continue
                assert state["status"] == "success" and receipt["bench_record"]["status"] == "recorded"
                assert len(bench) == 1 and bench[0][:2] == (str(run), "initial")
                assert (
                    abs(bench[0][2] - a["native_annual_return"]) < 2e-6 and abs(bench[0][3] - a["max_drawdown"]) < 2e-6
                )
                cfg = read(run / "config.json")
                provenance = read(run / "research_provenance.json")
                for f, key in [
                    ("config.json", "config_sha256"),
                    ("code/signal_engine.py", "signal_sha256"),
                    ("data_bridge.yaml", "bridge_sha256"),
                ]:
                    assert sha(run / f) == provenance[key]
                assert (
                    cfg["initial_cash"] == 10000
                    and cfg["leverage"] == 1
                    and cfg["us_cash_account"]
                    and cfg["us_whole_shares"]
                )
                assert cfg["evaluation_start_date"] == "2023-04-03" and cfg["end_date"] == "2026-09-30"
                assert cfg["research_account_return_basis"] == "net_price_return_excluding_all_cash_dividends"
                assert not any(e["kind"] in {"dividend", "cash_dividend"} for e in cfg["us_corporate_actions"])
                art = run / "artifacts"
                equity = pd.read_csv(art / "equity.csv", index_col=0, parse_dates=True)
                positions = pd.read_csv(art / "positions.csv", index_col=0, parse_dates=True)
                assert positions.iloc[-1].abs().max() < 1e-10
                values = np.r_[10000, equity.equity.to_numpy()]
                cagr = float((values[-1] / 10000) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1)
                dd = float((values / np.maximum.accumulate(values) - 1).min())
                assert abs(cagr - a["calendar_cagr"]) < 1e-12 and abs(dd - a["max_drawdown"]) < 1e-12
                a.update(meets_50_25=cagr >= 0.5 and dd >= -0.25, actual_sqlite_initial_bench=True)
                completed.append(a)
                bench_count += 1
                if a["policy"] == "baseline":
                    for name in ["equity.csv", "positions.csv", "target_positions.csv"]:
                        pd.testing.assert_frame_equal(
                            pd.read_csv(art / name, index_col=0, parse_dates=True, float_precision="round_trip"),
                            pd.read_csv(
                                Path(old[a["cost"]]["run_dir"]) / "artifacts" / name,
                                index_col=0,
                                parse_dates=True,
                                float_precision="round_trip",
                            ),
                            check_exact=True,
                        )
                    controls.append(
                        dict(
                            cost=a["cost"],
                            new_run=str(run),
                            old_run=old[a["cost"]]["run_dir"],
                            equity_positions_targets_exact=True,
                        )
                    )
            assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == sum(
                Path(x["run_dir"]).is_relative_to(batch) for x in completed
            )
    assert len(completed) == bench_count == 4 and len(unknown) == 4 and len(controls) == 2
    disabled=[]
    for batch in batches:
        receipt=read(batch/'factor_disable_receipts.json')
        assert receipt['batch']==str(batch) and receipt['all_isolated_artifacts_disabled']
        with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            statuses=db.execute('SELECT id,status,disabled_at FROM artifacts').fetchall()
            assert all(r[1]=='disabled' and r[2] for r in statuses)
            disabled.append(dict(batch=str(batch),disabled_artifacts=len(statuses)))
    screen = read(HERE / "screen_summary.json")
    predictive = []
    for r in screen["diagnostic_results"]:
        if r["split"] != "all" or r["factor"] not in {"forest_stock", "forest_macro", "blend"}:
            continue
        x = r["result"]
        predictive.append(
            dict(
                factor=r["factor"],
                ic_mean=x["ic_mean"],
                ir=x["ir"],
                positive_ratio=x["ic_positive_ratio"],
                passed=x["ic_mean"] >= 0.03 and x["ir"] >= 0.5 and x["ic_positive_ratio"] >= 0.55,
            )
        )
    assert not any(r["passed"] for r in predictive)
    save(
        HERE / "results.json",
        dict(
            native_attempts=8,
            actual_successful_native_accounts=4,
            actual_initial_bench_rows=4,
            accounts=completed,
            failed_accounts=unknown,
            matched_baseline_checks=controls,
            predictive_gates=predictive,
            source_model_fits=8,
            validation_trial_forests=168,
            model_predictions=40762,
            native_factor_analysis_calls=screen["native_factor_analysis_calls"],
            source_input_verification=read(HERE / "input_verification.json"),
            tree_verification=read(HERE / "tree_verification.json"),
            isolated_lifecycle=disabled,
            isolated_artifacts_disabled=sum(r["disabled_artifacts"] for r in disabled),
            target_audit_reconciliation=read(HERE / "initial_batch_reconciliation.json"),
            raw_predictors_reused=12,
            macro_states=1,
            model_feature_columns=25,
            independent_alpha_count_not25=True,
            new_corporate_action_requests=0,
            prior_failed_lightgbm_and_other_results_unchanged=True,
            source_inspired_not_full_paper_replication=True,
            selected_new_candidate=None,
            goal_complete=False,
            independent_oos=False,
            production_eligible=False,
            orders_submitted=0,
            services_changed=0,
        ),
    )
    for a in completed:
        print(a["policy"], a["cost"], f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}", flush=True)
    for a in unknown:
        print("UNKNOWN", a["policy"], a["cost"], flush=True)


if __name__ == "__main__":
    main()
