"""Read-only cross-project evidence inventory; does not import trading code."""

import ast
import hashlib
import json
import re
import sqlite3
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECTS = ["Vibe-Trading", "TradingAgents", "freqtrade", "CZ-Agent", "NostalgiaForInfinity"]
BASE = Path("/Users/chrise/GitHub")
RETURNS = {
    "cagr",
    "calendar_cagr",
    "net_cagr",
    "net_return",
    "total_return",
    "profit_total",
    "return",
    "net_return_pct",
    "profit_total_pct",
}
METRICS = RETURNS | {
    "max_drawdown",
    "max_close_drawdown",
    "maximum_close_drawdown",
    "reported_full_drawdown",
    "sampled_full_drawdown",
    "max_drawdown_account",
    "max_drawdown_pct",
    "sharpe",
    "sharpe_ratio",
    "daily_equity_sharpe",
    "ic_mean",
    "mean_ic",
    "ir",
    "ic_ir",
    "ic_positive_ratio",
}
CONTEXT = {
    "name",
    "strategy",
    "key",
    "market",
    "currency",
    "cost",
    "claim",
    "assumption_case",
    "capital",
    "capital_usd",
    "initial_capital",
    "starting_balance",
    "initial_equity",
    "start",
    "end",
    "start_date",
    "end_date",
    "status",
    "complete",
    "full_window",
    "run_dir",
    "source_path",
    "phase",
    "trading_mode",
    "timeframe",
    "bench_rows",
}
SKIP_PARTS = {
    "sources",
    "source",
    "raw",
    "raw_inputs",
    "inputs",
    "observations",
    "observations_live",
    "snapshots",
    "source_snapshot",
    "source_snapshots",
    "data_image",
    "engine_image",
    "vendor",
    "tests",
    "test",
    "fixtures",
    "node_modules",
    "backups",
    "backup",
}
MATCH = re.compile(
    r"(result|summary|comparison|assessment|performance|verification_(?:full|main)|factor_results|ic_summary)", re.I
)


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def scalar(v):
    return v is None or isinstance(v, (str, int, float, bool))


def nodes(value, pointer="", context=None):
    context = dict(context or {})
    if isinstance(value, dict):
        context.update({k: v for k, v in value.items() if k in CONTEXT and scalar(v)})
        metrics = {k: v for k, v in value.items() if k in METRICS and scalar(v) and v is not None}
        if metrics:
            yield {"pointer": pointer, "context": context, "reported_metrics": metrics}
        for k, v in value.items():
            if k in {
                "trades",
                "orders",
                "fills",
                "daily",
                "equity",
                "equity_curve",
                "nav",
                "positions",
                "events",
                "history",
                "label_missing",
                "source_sha256",
                "source_and_evidence_sha256",
            }:
                continue
            if isinstance(v, (list, dict)):
                yield from nodes(v, pointer + "/" + str(k), context)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            if isinstance(v, (list, dict)):
                yield from nodes(v, pointer + "/" + str(i), context)


def main():
    files = [Path(s) for s in (HERE / "file_inventory.txt").read_text().splitlines()]
    repos = []
    for name in PROJECTS:
        root = BASE / name

        def cmd(args):
            return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

        repos.append(
            {
                "project": name,
                "path": str(root),
                "head": cmd(["rev-parse", "HEAD"]),
                "branch": cmd(["branch", "--show-current"]),
                "inventory_paths": sum(p.is_relative_to(root) for p in files),
            }
        )
    reports, metric_nodes, errors, definitions, registry = [], [], [], [], []
    for p in files:
        if p.is_relative_to(HERE):
            continue
        rel = p.relative_to(BASE)
        owner = rel.parts[0]
        if p.name == "strategy_store.db":
            try:
                con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
                con.row_factory = sqlite3.Row
                tables = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
                counts = {
                    t: con.execute('select count(*) from "' + t.replace('"', '""') + '"').fetchone()[0] for t in tables
                }
                entries = []
                for table in tables:
                    if "artifact" in table and "history" not in table:
                        for row in con.execute('select * from "' + table.replace('"', '""') + '"'):
                            entries.append(
                                {
                                    k: row[k]
                                    for k in row.keys()
                                    if k in {"id", "artifact_id", "name", "artifact_type", "status", "universe"}
                                }
                            )
                registry.append({"path": str(p), "table_counts": counts, "artifacts": entries})
                con.close()
            except Exception as e:
                errors.append({"path": str(p), "error": str(e), "stage": "registry"})
            continue
        if any(x in SKIP_PARTS for x in rel.parts):
            continue
        if p.suffix == ".py" and any(x in str(rel).lower() for x in ["factor", "strateg", "signal_engine"]):
            try:
                raw = p.read_bytes()
                if len(raw) > 3_000_000:
                    continue
                tree = ast.parse(raw)
                classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
                functions = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                if classes or functions:
                    definitions.append(
                        {
                            "project": owner,
                            "path": str(p),
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "classes": classes,
                            "functions": functions,
                            "classification": "source definition inventory; not an independent tested strategy count",
                        }
                    )
            except Exception as e:
                errors.append({"path": str(p), "error": str(e), "stage": "source_ast"})
        if p.suffix != ".json" or not MATCH.search(p.name):
            continue
        try:
            size = p.stat().st_size
            if size > 64 * 1024 * 1024:
                errors.append({"path": str(p), "stage": "report", "error": "above_64MiB_read_limit", "bytes": size})
                continue
            raw = p.read_bytes()
            data = json.loads(raw)
            rows = list(nodes(data))
            digest = hashlib.sha256(raw).hexdigest()
            reports.append(
                {"project": owner, "path": str(p), "sha256": digest, "bytes": size, "metric_nodes": len(rows)}
            )
            metric_nodes.extend({"project": owner, "path": str(p), "sha256": digest, **r} for r in rows)
        except Exception as e:
            errors.append({"path": str(p), "error": str(e), "stage": "report"})
    save("projects.json", repos)
    save("report_inventory.json", reports)
    save("reported_metric_nodes.json", metric_nodes)
    save("source_definitions.json", definitions)
    save("native_registry_readback.json", registry)
    save("inventory_errors.json", errors)
    summary = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "projects": repos,
        "report_files_read": len(reports),
        "reports_by_project": dict(Counter(r["project"] for r in reports)),
        "reported_metric_nodes": len(metric_nodes),
        "definition_files": len(definitions),
        "unique_definition_content_hashes": len({r["sha256"] for r in definitions}),
        "native_registry_databases": len(registry),
        "errors_or_size_exclusions": len(errors),
        "raw_nodes_are_not_strategy_or_account_count": True,
        "forward_proof_required_for_historical_ranking": False,
        "new_backtests": 0,
        "orders": 0,
        "deployments": 0,
        "excluded_path_components": sorted(SKIP_PARTS),
    }
    save("inventory_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
