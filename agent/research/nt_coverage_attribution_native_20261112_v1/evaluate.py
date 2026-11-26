"""Read actual control benches and compare complete native financial paths."""

from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    folder = HERE / "runtime/accounts_v1"
    for path, digest in p["inputs"].items():
        assert sha(path) == digest, path
    complete = read(folder / "completion.json")
    assert complete["attempts"] == complete["tool_success"] == 2 and not complete["source_drift"]
    rows = read(folder / "per_account_audits.json")
    assert len(rows) == 2
    original = read(Path(p["parent_prepared"]).parents[2] / "results.json")
    comparisons = []
    with sqlite3.connect((folder / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == 2
        states = db.execute("SELECT status,disabled_at FROM artifacts").fetchall()
        assert len(states) == 2 and all(s[0] == "disabled" and s[1] for s in states)
        for row in rows:
            run = Path(row["run_dir"])
            assert read(run / "state.json")["status"] == "success"
            assert read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
            bench = db.execute(
                "SELECT run_dir,bench_type,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?",
                (row["artifact_id"],),
            ).fetchall()
            assert (
                len(bench) == 1
                and bench[0][:2] == (str(run), "initial")
                and abs(bench[0][2] - row["native_annual_return"]) < 2e-6
                and abs(bench[0][3] - row["max_drawdown"]) < 2e-6
            )
            cfg = read(run / "config.json")
            assert (
                cfg["initial_cash"] == 10000
                and cfg["evaluation_start_date"] == "2023-04-03"
                and cfg["end_date"] == "2026-09-30"
            )
            assert (
                cfg["research_account_return_basis"] == "net_price_return_excluding_all_cash_dividends"
                and cfg["leverage"] == 1
            )
            equity = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True)
            values = np.r_[10000, equity.equity.to_numpy()]
            cagr = (values[-1] / 10000) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1
            dd = (values / np.maximum.accumulate(values) - 1).min()
            assert abs(cagr - row["calendar_cagr"]) < 1e-12 and abs(dd - row["max_drawdown"]) < 1e-12
            prior = next(a for a in original["accounts"] if a["policy"] == "nt_blend" and a["cost"] == row["cost"])
            checks = {}
            for name in ["equity.csv", "positions.csv", "target_positions.csv"]:
                a = pd.read_csv(run / "artifacts" / name, index_col=0, parse_dates=True, float_precision="round_trip")
                b = pd.read_csv(
                    Path(prior["run_dir"]) / "artifacts" / name,
                    index_col=0,
                    parse_dates=True,
                    float_precision="round_trip",
                )
                pd.testing.assert_frame_equal(a, b, check_exact=True)
                checks[name] = True
            comparisons.append(
                dict(
                    cost=row["cost"],
                    neutral_run=str(run),
                    nt_blend_run=prior["run_dir"],
                    financial_paths_exact=checks,
                    calendar_cagr_delta=float(cagr - prior["calendar_cagr"]),
                    max_drawdown_delta=float(dd - prior["max_drawdown"]),
                )
            )
    result = dict(
        native_attempts=2,
        actual_successful_native_accounts=2,
        actual_initial_bench_rows=2,
        accounts=rows,
        comparisons=comparisons,
        nt_specific_incremental_funded_return_observed=False,
        conclusion="Coverage-only control reproduces both full NT-blend financial paths exactly;no observed incremental NT information benefit",
        post_result_control_not_candidate=True,
        new_factors=0,
        native_factor_analysis_calls=0,
        isolated_clones_disabled=2,
        goal_complete=False,
        production_eligible=False,
        orders_submitted=0,
        services_changed=0,
    )
    save(HERE / "results.json", result)
    print(
        "VERIFIED_NT_COVERAGE_ATTRIBUTION two actual native benches;both financial paths exact;no incremental NT alpha",
        flush=True,
    )


if __name__ == "__main__":
    main()
