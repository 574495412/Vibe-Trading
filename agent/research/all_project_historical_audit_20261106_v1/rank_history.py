"""Compare preserved account cohorts and independently recompute native NAV metrics."""

import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
SOURCES = {}


def sha(p):
    p = Path(p)
    value = hashlib.sha256(p.read_bytes()).hexdigest()
    SOURCES[str(p)] = value
    return value


def read(p):
    sha(p)
    return json.loads(Path(p).read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def cohort(label, contract, rows, evidence):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["cost"], r.get("claim", "default"))].append(r)
    rankings = []
    for (cost, claim), rs in sorted(groups.items()):
        complete = sorted([r for r in rs if r["complete"]], key=lambda r: r["cagr"], reverse=True)
        eligible = [r for r in complete if r["drawdown"] <= 0.35]
        for i, r in enumerate(complete, 1):
            r["return_rank"] = i
            r["within_drawdown_35"] = r["drawdown"] <= 0.35
            r["rank_within_drawdown_35"] = eligible.index(r) + 1 if r in eligible else None
        rankings.append(
            {
                "cost": cost,
                "claim": claim,
                "return_leader": complete[0]["name"] if complete else None,
                "return_leader_with_drawdown_35": eligible[0]["name"] if eligible else None,
                "ranked": complete,
                "unknown": [r for r in rs if not r["complete"]],
            }
        )
    return {"label": label, "contract": contract, "evidence": evidence, "forward_required": False, "rankings": rankings}


def native_rows(name, filename, checks):
    source = RESEARCH / name / filename
    rows = read(source)["accounts"]
    output = []
    for r in rows:
        run = Path(r["run_dir"])
        config = read(run / "config.json")
        provenance = read(run / "research_provenance.json")
        for path, key in [
            (run / "config.json", "config_sha256"),
            (run / "code/signal_engine.py", "signal_sha256"),
            (run / "data_bridge.yaml", "bridge_sha256"),
        ]:
            assert sha(path) == provenance[key], str(path)
        db = run.parents[1] / "strategy_store.db"
        con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
        benches = con.execute(
            "select max_drawdown, run_dir from bench_history where artifact_id=?", (r["artifact_id"],)
        ).fetchall()
        con.close()
        assert len(benches) == r["bench_rows"]
        row = {
            "name": r["name"],
            "cost": r["cost"],
            "claim": r["claim"],
            "market": r.get("market", "US"),
            "capital": config["initial_cash"],
            "complete": r["complete"],
            "source": str(source),
            "run_dir": str(run),
            "bench_rows": len(benches),
        }
        if not r["complete"]:
            assert not benches
            row["reason"] = r.get("reason") or r.get("failure_reason")
            output.append(row)
            checks.append({"run_dir": str(run), "complete": False, "bench_rows": 0, "reason": row["reason"]})
            continue
        path = run / "artifacts/equity.csv"
        sha(path)
        eq = pd.read_csv(path, index_col=0, parse_dates=True)
        values = np.r_[config["initial_cash"], eq.equity.to_numpy()]
        dd = float(-np.min(values / np.maximum.accumulate(values) - 1))
        total = float(values[-1] / values[0] - 1)
        elapsed = (eq.index[-1] - eq.index[0]).days
        if name.startswith("source_strategy"):
            cagr = (1 + total) ** (365.2425 / (elapsed + 1)) - 1
            reported = r["net_cagr"]
        else:
            cagr = (1 + total) ** (365.25 / elapsed) - 1
            reported = r["calendar_cagr"]
        assert abs(cagr - reported) < 1e-10
        assert abs(dd - abs(r["max_drawdown"])) < 2e-6
        assert abs(total - r["total_return"]) < 1e-10
        assert len(benches) == 1 and abs(abs(benches[0][0]) - dd) < 2e-6
        row.update(
            cagr=cagr, drawdown=dd, total_return=total, start=str(eq.index[0].date()), end=str(eq.index[-1].date())
        )
        output.append(row)
        checks.append(
            {
                "run_dir": str(run),
                "complete": True,
                "nav_rows": len(eq),
                "cagr_difference": cagr - reported,
                "drawdown_difference": dd - abs(r["max_drawdown"]),
                "actual_bench_readback": True,
            }
        )
    return output


def main():
    groups, checks = [], []
    for name in [
        "native_factor_migration_20261106_v1",
        "paper_factor_rd_20261106_v1",
        "multisource_factor_rd_20261106_v1",
    ]:
        rows = native_rows(name, "results_summary.json", checks)
        groups.append(
            cohort(
                name,
                "USD10000; 2023-01-03..2026-09-30; native cash equity; 30/60bp commission plus 10/20bp slip; gross/zero unavailable claims; whole shares. Keep each frozen engine version separate.",
                rows,
                "native_backtest_and_actual_bench",
            )
        )
    rows = native_rows("source_strategy_rd_20261106_v1", "verification_main_v1.json", checks)
    for market in ["US", "HK"]:
        groups.append(
            cohort(
                "source_strategy_" + market,
                "US: USD10000, 2015-01-02..2026-09-30; HK: HKD100000, 2025-01-02..2026-09-30. Native frozen cash contracts; fail-closed volume guard. HK current-lot historical scenario, gross/zero nonspendable dividend claims.",
                [r for r in rows if r["market"] == market],
                "native_backtest_and_actual_bench",
            )
        )
    source = RESEARCH / "return_risk_rd_20261106_v1/results_summary.json"
    rs = read(source)["accounts"]
    for capital in [10000, 100000]:
        rows = [
            {
                "name": r["name"],
                "cost": r["cost"],
                "claim": "default",
                "complete": True,
                "cagr": r["cagr"],
                "drawdown": abs(r["max_close_drawdown"]),
                "total_return": r["return"],
                "source": str(source),
                "capital": capital,
            }
            for r in rs
            if r["capital_usd"] == capital
        ]
        groups.append(
            cohort(
                "US_long_" + str(capital),
                "USD"
                + str(capital)
                + "; 2015-01-02..2026-09-30; frozen legacy cash-account engine; standard30bp+10bp slip, stress60bp+20bp; whole shares; capacity-limited fills (not abort-on-capacity).",
                rows,
                "legacy_account_auxiliary_not_native_bench",
            )
        )
    source = RESEARCH / "factor_etf_combinations_20261105_v1/assessment.json"
    rs = read(source)["summaries"]
    extra = RESEARCH / "factor_etf_combinations_20261105_v1/benchmark_review.json"
    rs += read(extra)["account_controls"]
    rows = [
        {
            "name": r["name"],
            "cost": r["cost"],
            "complete": True,
            "cagr": r["cagr"],
            "drawdown": abs(r["max_close_drawdown"]),
            "total_return": r["return"],
            "source": str(source if r["name"] not in ["SPY_monthly", "QQQ_monthly"] else extra),
            "capital": 100000,
        }
        for r in rs
    ]
    groups.append(
        cohort(
            "US_long_100000_all_ETF_variants",
            "USD100000; 2015-01-02..2026-09-30; includes unchanged buy-and-hold AND monthly reinvestment policies as distinct strategies; standard30bp+10bp slip, double60bp+20bp; dividend30% withholding model.",
            rows,
            "legacy_account_auxiliary_not_native_bench",
        )
    )
    source = RESEARCH / "earnings_factor_rd_20261106_v1/results_summary.json"
    rows = []
    for r in read(source)["accounts"]:
        row = {
            "name": r["strategy"],
            "cost": r["cost"],
            "claim": r["assumption_case"],
            "complete": r["full_window"],
            "source": str(source),
            "capital": r["capital_usd"],
        }
        if row["complete"]:
            row.update(
                cagr=r["metrics"]["cagr"],
                drawdown=abs(r["metrics"]["max_drawdown"]),
                total_return=r["metrics"]["total_return"],
            )
        else:
            row["reason"] = r.get("failure")
        rows.append(row)
    groups.append(
        cohort(
            "US_short_10000_including_QQQ",
            "USD10000; 2023-01-03..2026-09-30; frozen legacy cash-account engine; standard30bp+10bp slip, stress60bp+20bp; original rounding; gross/zero unavailable claims.",
            rows,
            "legacy_account_auxiliary_not_native_bench",
        )
    )
    save("historical_rankings.json", groups)
    save(
        "native_metric_verification.json",
        {
            "runs": len(checks),
            "complete": sum(r["complete"] for r in checks),
            "nav_rows": sum(r.get("nav_rows", 0) for r in checks),
            "checks": checks,
            "scope": "Fresh saved-NAV return/drawdown calculation, immutable config/signal/bridge hash checks, actual SQLite bench readbacks. Prior independent fill/cash audits retained, not rerun here.",
        },
    )
    save("ranking_sources.json", SOURCES)
    for g in groups:
        print(g["label"], [(r["cost"], r["claim"], r["return_leader_with_drawdown_35"]) for r in g["rankings"]])


if __name__ == "__main__":
    main()
