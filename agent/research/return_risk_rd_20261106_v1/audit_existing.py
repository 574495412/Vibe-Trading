"""Read-only audit of existing evidence; write only into a new output directory.

Example (from repository root):
  .venv/bin/python agent/research/return_risk_rd_20261106_v1/audit_existing.py \
      --output /tmp/vibe-existing-audit-001

Use --skip-service for an entirely offline audit without private-runtime reads.
The HTTP path is fixed and GET-only. Credentials are never read. Existing output
paths are refused; the original gap_evidence.json and gap_audit.md are untouched.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.request
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ETF = "factor_etf_combinations_20261105_v1"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with Path(path).open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def safe_number(value):
    try:
        result = Decimal(str(value))
        return str(result) if result.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def safe_phase(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Z0-9_]{1,100}", value) else "UNKNOWN"


def safe_time(value):
    try:
        return datetime.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def safe_day(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def safe_positions(value):
    return {symbol: safe_number(value.get(symbol)) for symbol in ("QUAL.US", "MTUM.US")} if isinstance(value, dict) else {}


def service_snapshot():
    """Never return unrestricted HTTP/private bodies, IDs or error messages."""
    result = {}
    try:
        request = urllib.request.Request("http://127.0.0.1:8899/api/paper-broker-services", method="GET")
        with urllib.request.urlopen(request, timeout=8) as response:
            raw = json.loads(response.read(100_001))
        rows = []
        for item in raw if isinstance(raw, list) else []:
            if item.get("id") != "longbridge-paper-10000":
                continue
            rows.append({
                "id": "longbridge-paper-10000", "phase": safe_phase(item.get("phase")),
                **{key: item.get(key) is True for key in ("alive", "execution_enabled", "broker_verified", "notification_accepted")},
                "capital_usd": safe_number(item.get("capital_usd")),
                "checked_at_utc": safe_time(item.get("checked_at_utc")),
                "strategy_orders": safe_number(item.get("strategy_orders")),
                "strategy_fill_quantity": safe_number(item.get("strategy_fill_quantity")),
                "first_execution_session": safe_day(item.get("first_execution_session")),
                "positions": safe_positions(item.get("positions")),
            })
        result["service_api_snapshot"] = rows
    except Exception as exc:
        result["service_api_snapshot"] = {"available": False, "error_type": type(exc).__name__}
    runtime = Path.home() / ".vibe-trading/longbridge-paper-10000"
    try:
        payload = json.loads((runtime / "status.json").read_text())
        result["private_status_safe_snapshot"] = {
            "state": safe_phase(payload.get("state")),
            "checked_at_utc": safe_time(payload.get("checked_at_utc")),
            **{key: payload.get(key) is True for key in ("orders_enabled", "real_orders_enabled", "paper_environment_verified")},
            **{key: safe_number(payload.get(key)) for key in ("strategy_capital_usd", "strategy_orders", "strategy_fill_quantity")},
            "strategy_positions": safe_positions(payload.get("strategy_positions")),
            "first_execution_session": safe_day(payload.get("first_execution_session")),
        }
        release_path = runtime / "execution_release.json"
        release = json.loads(release_path.read_text())
        sources = release.get("source_hashes", {})
        result["execution_release_safe_verification"] = {
            "sha256": sha(release_path),
            "paper_execution_enabled": release.get("paper_execution_enabled") is True,
            "real_orders_enabled": release.get("real_orders_enabled") is True,
            "protected_source_count": len(sources),
            "protected_source_hashes_match": bool(sources) and all(Path(p).is_file() and sha(p) == digest for p, digest in sources.items()),
        }
    except Exception as exc:
        result["private_snapshot_error"] = {"available": False, "error_type": type(exc).__name__}
    return result


def audit(skip_service=False):
    sources = {}

    def read(name, filename):
        relative = f"agent/research/{name}/{filename}"
        path = ROOT / relative
        sources[relative] = sha(path)
        return json.loads(path.read_text())

    assessment = read(ETF, "assessment.json")
    benchmark = read(ETF, "benchmark_review.json")
    data = read(ETF, "data.json")
    summaries = {(r["cost"], r["name"]): r for r in assessment["summaries"] + benchmark["account_controls"]}
    fields = ["name", "cost", "return", "cagr", "max_close_drawdown", "average_gross", "fees", "slippage", "turnover_initial_capital", "fills", "block_returns", "sessions", "end_nav", "capacity_binding_orders", "cash_limited_orders"]
    etf = [{key: row[key] for key in fields} for row in summaries.values() if not row["name"].endswith("_buyhold")]
    recomputed = []
    with localcontext() as context:
        context.prec = 50
        for cost in ["base", "double"]:
            for name in ["quality_momentum", "SPY_monthly", "QQQ_monthly", "QUAL_monthly", "MTUM_monthly"]:
                label = cost + "__" + name
                account = read(ETF, f"execution/{label}/account.json")
                curve = account["curve"]
                peak, drawdown, max_error = Decimal(100000), Decimal(0), Decimal(0)
                for row in curve:
                    nav = Decimal(row["nav"])
                    peak = max(peak, nav)
                    drawdown = max(drawdown, 1 - nav / peak)
                    expected = (Decimal(row["cash"])
                                + sum(Decimal(q) * Decimal(data["prices"][s][row["date"]]["close"]) for s, q in row["positions"].items())
                                + sum(Decimal(v["amount"]) for v in row["receivables"].values()))
                    max_error = max(max_error, abs(nav - expected))
                total_return = float(Decimal(curve[-1]["nav"]) / Decimal(100000) - 1)
                years = ((date.fromisoformat(curve[-1]["date"]) - date.fromisoformat(curve[0]["date"])).days + 1) / 365.2425
                cagr = (1 + total_return) ** (1 / years) - 1
                expected_summary = summaries[(cost, name)]
                assert abs(total_return - expected_summary["return"]) < 1e-12, label
                assert abs(cagr - expected_summary["cagr"]) < 1e-12, label
                assert abs(float(drawdown) - expected_summary["max_close_drawdown"]) < 1e-12, label
                assert max_error < Decimal("1e-20"), label
                recomputed.append({"label": label, "curve_rows": len(curve), "return": total_return, "cagr": cagr,
                                   "max_close_drawdown": float(drawdown),
                                   "maximum_cash_plus_marked_positions_plus_receivables_nav_error_usd": str(max_error),
                                   "summary_comparison_tolerance": 1e-12})
    broad = read("broad_factor_inputs_20261105_v1", "diagnostics.json")
    quarter = read("quarterly_earnings_inputs_20261105_v1", "diagnostics.json")
    qbuild = read("quarterly_earnings_inputs_20261105_v1", "build_receipt.json")
    qverify = read("quarterly_earnings_inputs_20261105_v1", "verification.json")
    execution = read("execution_diagnostics_20261105_v1", "evaluation.json")
    cash = read("cash_yield_combinations_20261105_v1", "evaluation.json")
    trend = read("trend_component_completion_20261105_v1", "evaluation.json")
    read("trend_structure_combinations_20261105_v1", "evaluation.json")
    read("broad_price_units_20261105_v1", "critical_cases.json")

    def pair(left, right):
        l, r = summaries[("base", left)], summaries[("base", right)]
        return {"left": left, "right": right, "cagr_delta_pp": 100 * (l["cagr"] - r["cagr"]),
                "cumulative_return_delta_pp": 100 * (l["return"] - r["return"]),
                "drawdown_delta_pp": 100 * (l["max_close_drawdown"] - r["max_close_drawdown"]),
                "average_gross_delta_pp": 100 * (l["average_gross"] - r["average_gross"])}

    now = datetime.now(timezone.utc)
    result = {
        "audit_at_utc": now.isoformat(), "user_facing_date": now.astimezone(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d Asia/Shanghai"),
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "audit_code_sha256": sha(__file__),
        "evidence_scope": "Read-only existing research; primary ETF account curves independently recomputed; not a new economic backtest or independent complete fill replay.",
        "sources_sha256": sources, "etf_same_contract_summaries": etf,
        "etf_primary_curve_recalculation": recomputed,
        "etf_comparisons": [pair("quality_momentum", "SPY_monthly"), pair("quality_momentum", "MTUM_monthly"), pair("inverse_vol_four", "equal_four"), pair("absolute_relative_momentum_two", "relative_momentum_two")],
        "etf_statistical_comparisons": benchmark["quality_momentum_comparisons"],
        "annual_factor_input_coverage": {"denominator": broad["issuer_decision_denominator"], "counts": broad["factor_coverage"]},
        "annual_rank_dependence_medians": {k: v["median"] for k, v in broad["dependence"].items()},
        "quarterly_build": qbuild, "quarterly_common_range": quarter["all_five_common_range_after_sector_minimum"],
        "quarterly_rank_dependence_medians": {k: v["median"] for k, v in quarter["dependence"].items()},
        "quarterly_verification": qverify, "execution_comparisons": execution["comparisons"],
        "execution_factorial_effects": execution["effects"], "trend_component_increments": trend["combination_increments"],
        "cash_yield_outcomes": [{k: row[k] for k in ["candidate", "cost", "metrics", "SPY_metrics", "full_return_gap_percentage_points", "gates"] if k in row} for row in cash["outcomes"]],
        "cash_yield_sensitivity": cash["sensitivity"], "orders_submitted_by_audit": 0, "existing_files_modified_by_audit": 0,
        "service_snapshot_skipped": skip_service,
    }
    if not skip_service:
        result.update(service_snapshot())
    # Fail if source files changed during the read/recalculation.
    assert all(sha(ROOT / path) == digest for path, digest in sources.items())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Must not exist; default is a fresh timestamped directory under audit_runs/")
    parser.add_argument("--skip-service", action="store_true", help="Do not access HTTP or private runtime files")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = args.output or HERE / "audit_runs" / stamp
    output.mkdir(parents=True, exist_ok=False)
    result = audit(args.skip_service)
    write_new(output / "gap_evidence.json", result)
    rows = sum(row["curve_rows"] for row in result["etf_primary_curve_recalculation"])
    note = (f"# Existing evidence audit\n\nRead-only audit at {result['audit_at_utc']}. "
            f"Verified {rows} primary daily records against cash, marked positions and receivables. "
            "Historical summaries matched within 1e-12. This does not independently replay all fills.\n\n"
            "Original gap_audit.md and gap_evidence.json are preserved. New operational snapshots are time-specific; "
            "refer to this run's JSON rather than the historical report for current service state.\n")
    with (output / "README.md").open("x") as stream:
        stream.write(note)
    print(json.dumps({"output": str(output.resolve()), "primary_daily_rows_verified": rows, "source_files": len(result["sources_sha256"]), "service_snapshot_skipped": args.skip_service}))


if __name__ == "__main__":
    main()
