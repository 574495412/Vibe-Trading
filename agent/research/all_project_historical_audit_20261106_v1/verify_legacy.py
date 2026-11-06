"""Recompute cited legacy account metrics without rerunning a strategy."""

import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(p):
    raw = p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix == ".gz" else raw)


def verify(path, expected, capital, nav_key, cagr_key, dd_key, earnings_anchor=False):
    curve = read(path)["curve"]
    values = np.r_[capital, [float(r[nav_key]) for r in curve]]
    total = float(values[-1] / capital - 1)
    dd = float(-np.min(values / np.maximum.accumulate(values) - 1))
    days = (pd.Timestamp(curve[-1]["date"]) - pd.Timestamp(curve[0]["date"])).days + 1
    exponent = 365.2425 / days
    if earnings_anchor:
        exponent = 365.25 / (pd.Timestamp(curve[-1]["date"]) - pd.Timestamp("2022-12-30")).days
    cagr = (1 + total) ** exponent - 1
    assert abs(cagr - expected[cagr_key]) < 1e-10, str(path)
    assert abs(dd - abs(expected[dd_key])) < 1e-10, str(path)
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "nav_rows": len(curve),
        "cagr": cagr,
        "drawdown": dd,
        "passed": True,
    }


def main():
    checks = []
    base = ROOT / "return_risk_rd_20261106_v1"
    for r in read(base / "results_summary.json")["accounts"]:
        checks.append(
            verify(
                base / "results_v1" / (r["account"] + ".json.gz"),
                r,
                r["capital_usd"],
                "nav",
                "cagr",
                "max_close_drawdown",
            )
        )
    base = ROOT / "factor_etf_combinations_20261105_v1"
    rows = read(base / "assessment.json")["summaries"] + read(base / "benchmark_review.json")["account_controls"]
    for r in rows:
        checks.append(
            verify(
                base / "execution" / (r["cost"] + "__" + r["name"]) / "account.json",
                r,
                100000,
                "nav",
                "cagr",
                "max_close_drawdown",
            )
        )
    base = ROOT / "earnings_factor_rd_20261106_v1"
    for r in read(base / "results_summary.json")["accounts"]:
        if not r["full_window"]:
            continue
        name = "__".join([r["assumption_case"], r["cost"], r["strategy"]]) + ".json.gz"
        checks.append(
            verify(
                base / "runs/v2_ctlt" / name,
                r["metrics"],
                r["capital_usd"],
                "equity",
                "cagr",
                "max_drawdown",
                earnings_anchor=True,
            )
        )
    result = {
        "accounts": len(checks),
        "nav_rows": sum(r["nav_rows"] for r in checks),
        "checks": checks,
        "scope": "Saved full-window NAV arithmetic only; historical execution contracts remain distinct from native backtests.",
    }
    (HERE / "legacy_metric_verification.json").write_text(json.dumps(result, indent=2) + "\n")
    print({k: result[k] for k in ["accounts", "nav_rows"]})


if __name__ == "__main__":
    main()
