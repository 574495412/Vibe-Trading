"""Extend the frozen diffusion factor to an earlier independently observed year."""

from pathlib import Path
import sys

import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_diffusive_residual_20261126_v1.study import (
    BTC, CANDIDATE, CONTROLS, COSTS, DAY, WINDOW, Registry, checked, evaluate, frame, prepared, read, receipt, write,
)
from crypto_weekly_high_anchor_20261126_v1.study import DELAY, WEEK


ARCHIVE = HERE.parent / "crypto_weekly_high_anchor_20261126_v1"
ARTIFACTS = ARCHIVE / "diagnostics/pooled"
YEAR_END = pd.Timestamp("2025-01-01T00:00:00Z")
ELIGIBILITY = ARTIFACTS / "gross/core_weekly_high_anchor/factor.csv.gz"
LABELS = {"gross": ARTIFACTS / "gross/labels.csv.gz", "funding": ARTIFACTS / "funding_to_open.csv.gz"}


def main():
    original = receipt(HERE / "result.json")
    basis = receipt(ARCHIVE / "freeze.json")
    archive = read(checked(basis))
    governance = {
        "source": receipt(Path(__file__)), "original_failed_gate": original,
        "earlier_weekly_archive": basis, "market": archive["market_manifest"],
        "cached_inputs": [receipt(path) for path in (ELIGIBILITY, *LABELS.values())],
        "method": next(ref for ref in read(checked(read(checked(original))["freeze"]))["sources"]
                       if ref["path"] == str(HERE / "study.py")),
        "scope": "Use prior point-in-time 52-week eligibility in the 2024 label archive for all three models. "
                 "Only dates with the full seven-day, five-minute delayed horizon ending in 2024 are retained. "
                 "Compare both costs using unchanged definitions, without reopening the already failed 2025–26 gate.",
        "orders_enabled": False,
    }
    checked(governance["method"])
    anchor = HERE / "earlier_2024_freeze.json"
    if anchor.exists():
        assert read(anchor) == governance
    else:
        write(anchor, governance)
    all_rows = frame(ELIGIBILITY)
    dates = all_rows.index[(all_rows.index.year == 2024) & (all_rows.index + WEEK + DELAY < YEAR_END)]
    eligible = all_rows.loc[dates].notna()
    if BTC in eligible:
        eligible[BTC] = False
    labels = {field: frame(path).loc[dates] for field, path in LABELS.items()}
    assert all(x.columns.equals(eligible.columns) for x in labels.values())
    calendar = pd.date_range(dates[0] - WINDOW * DAY, dates[-1], freq="D")
    panel, coverage = prepared(archive["market_manifest"], eligible, calendar)
    registry = Registry(zoo_root=HERE / "zoo")
    scores = {name: registry.compute(name, panel) for name in (CANDIDATE, *CONTROLS)}
    assert all(x.notna().equals(panel["close"].notna()) for x in scores.values())
    out = evaluate(HERE / "diagnostics/earlier_2024", scores,
                   {field: data.loc[panel["close"].index] for field, data in labels.items()})
    short_check = {}
    for cost in map(str, COSTS):
        rows = out["by_cost_bp"][cost]
        short = rows[CANDIDATE]["short"]
        short_check[cost] = {
            "positive_and_above_controls": short["mean"] > max(0, *(rows[n]["short"]["mean"] for n in CONTROLS)),
            "more_up_5_less_down_5_than_controls": all(
                short["up_5pct"] > rows[n]["short"]["up_5pct"] and short["down_5pct"] <= rows[n]["short"]["down_5pct"]
                for n in CONTROLS
            ),
        }
    write(HERE / "earlier_2024_result.json", {
        "freeze": receipt(anchor), "older_coverage": coverage, "results": out, "short_checks": short_check,
        "native_factor_analysis_calls": 6, "orders_enabled": False,
    })
    print(coverage, short_check, flush=True)


if __name__ == "__main__":
    main()
