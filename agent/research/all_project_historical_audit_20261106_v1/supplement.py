"""Attach explicit crypto cohorts, source coverage and factor-only evidence."""

import ast
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path("/Users/chrise/GitHub")


def read(p):
    return json.loads(Path(p).read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main():
    sources = {}
    groups = []
    root = BASE / "freqtrade/user_data/crypto_quant"
    for label, path in [
        ("futures_six_pairs", root / "matched_strategy_comparison_20261105_analysis_v001/comparison.json"),
        ("futures_forty_pairs", root / "wide_strategy_three_candidate_20261105_analysis_v001/comparison.json"),
    ]:
        d = read(path)
        sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        rows = [
            {k: r[k] for k in ["candidate", "cost_bps_per_side", "net_return", "hourly_mark_drawdown", "start", "end"]}
            for r in d["rows"]
            if r["name"] == "continuous"
        ]
        groups.append(
            {
                "group": label,
                "capital": 1000,
                "currency": "USDT",
                "leverage": 1,
                "trading_mode": "futures",
                "source": str(path),
                "rows": rows,
                "return_kind": "cumulative net, not CAGR",
                "drawdown_kind": "hourly full-position mark OPEN",
            }
        )
    path = root / "spot_baseline_long_analysis_20261105_v001/comparison.json"
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    rows = [
        {k: r[k] for k in ["candidate", "cost_bps_per_side", "continuous_return", "five_minute_open_drawdown"]}
        for r in read(path)["account_rows"]
    ]
    groups.append(
        {
            "group": "spot_thirty_six_pairs",
            "capital": 1000,
            "currency": "USDT",
            "start": "2025-01-01",
            "end": "2026-08-31 23:00 UTC",
            "source": str(path),
            "rows": rows,
            "return_kind": "cumulative net, not CAGR",
            "drawdown_kind": "five-minute full-position OPEN",
            "known_limitation": "X8 official lookahead diagnostic has unresolved exit-time discrepancies; this is a backtest validity issue, not a forward-profit requirement.",
        }
    )
    path = HERE.parent / "core_factor_evidence_20261104/spot_results.json"
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    rows = [
        {
            k: r[k]
            for k in [
                "scenario",
                "initial_usdt",
                "start",
                "end",
                "total_return",
                "cagr",
                "max_daily_close_drawdown",
                "fee",
                "slippage",
                "extra_delay_days",
                "decision_weekday",
                "fixed_80_hold",
            ]
        }
        for r in read(path)["results"]
    ]
    groups.append(
        {
            "group": "BTC_ETH_28_day_legacy",
            "source": str(path),
            "rows": rows,
            "evidence": "Legacy independent daily proxy, not native Freqtrade; no historical lot/min-notional/capacity model. Weekday variants retained, not new discoveries.",
        }
    )
    save("crypto_historical_cohorts.json", groups)
    factors = []
    for name in [
        "native_factor_migration_20261106_v1",
        "paper_factor_rd_20261106_v1",
        "multisource_factor_rd_20261106_v1",
    ]:
        path = HERE.parent / name / "factor_results.json"
        sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        data = read(path)
        for factor, r in data.get("results", data).items():
            if not isinstance(r, dict):
                continue
            m = r.get("result", r)
            if "ic_mean" not in m:
                continue
            factors.append(
                {
                    "batch": name,
                    "factor": factor,
                    "source": str(path),
                    **{k: m[k] for k in ["ic_mean", "ir", "ic_positive_ratio", "ic_count"] if k in m},
                    "account_profit_inferred_from_ic": False,
                }
            )
    save("factor_diagnostics.json", factors)
    nfi = BASE / "NostalgiaForInfinity"
    author = []
    for p in sorted((nfi / "docs/backtest-results").rglob("*.md")):
        text = p.read_text()
        author.append(
            {
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "headings": [s for s in text.splitlines() if s.startswith("#")],
                "classification": "Upstream author report; not another local account. Monthly/average drawdown summaries do not establish continuous account max drawdown.",
            }
        )
    definitions = []
    for p in sorted(nfi.glob("*.py")):
        tree = ast.parse(p.read_bytes())
        definitions.append(
            {
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "classes": [n.name for n in tree.body if isinstance(n, ast.ClassDef)],
            }
        )
    save(
        "nfi_upstream_inventory.json",
        {
            "head": read(HERE / "projects.json")[-1]["head"],
            "definitions": definitions,
            "author_documents": author,
            "locally_reproduced_versions_ranked_in_freqtrade": True,
            "current_checkout_performance_inferred_from_older_version": False,
        },
    )
    old = read(HERE / "normalized/accounts.json")["accounts"]
    fields = [
        "owner",
        "strategy",
        "study",
        "kind",
        "market",
        "currency",
        "start",
        "end",
        "capital",
        "net_return",
        "reported_full_drawdown",
        "source_path",
    ]
    with (HERE / "all_normalized_accounts.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: r.get(k) for k in fields} for r in old)
    with (HERE / "equity_rankings.csv").open("w", newline="") as f:
        fields = [
            "cohort",
            "cost",
            "claim",
            "name",
            "complete",
            "cagr",
            "drawdown",
            "return_rank",
            "rank_within_drawdown_35",
            "source",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for g in read(HERE / "historical_rankings.json"):
            for rank in g["rankings"]:
                for r in rank["ranked"] + rank["unknown"]:
                    writer.writerow({"cohort": g["label"], **{k: r.get(k) for k in fields if k != "cohort"}})
    save("supplement_sources.json", sources)
    print(
        json.dumps(
            {
                "crypto_cohorts": len(groups),
                "factor_diagnostics": len(factors),
                "upstream_author_documents": len(author),
                "nfi_definition_files": len(definitions),
            }
        )
    )


if __name__ == "__main__":
    main()
