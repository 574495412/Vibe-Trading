"""Compare market-reference salience with BTC salience and ordinary reversal."""

from math import fsum
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_downside_beta_20261126_v1.study import BTC, quote_labels
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, IndependentShardRead, WEEK, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, Registry, checked, read, receipt, write


START = pd.Timestamp("2025-01-01", tz="UTC")
YEARS = ("2025", "2026")
ALPHA = "core_crypto_market_salience_7"
CONTROL = ("core_crypto_btc_salience_7", "core_crypto_salience_reversal_7")
MODELS = (ALPHA, *CONTROL)


def prepare(manifest_ref):
    manifest = read(checked(manifest_ref))
    schedule = read(checked(manifest["schedule"]))
    stop = pd.Timestamp(manifest["stop_exclusive"])
    grid = pd.date_range(START.normalize() - 8 * DAY, stop - DAY, freq="D").as_unit("ns")
    decisions = pd.date_range(START, stop - WEEK - DELAY, freq="W-MON").as_unit("ns")
    gates = [schedule["days"][date.date().isoformat()] for date in grid]
    for date, row in zip(grid, gates, strict=True):
        assert len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < date
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in gates], index=grid).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest_ref)
    daily = {pair: positive_series(reader(pair, "1d-futures"), "close", positive_volume=True).shift(freq=DAY).reindex(grid)
             for pair in active}
    closes = pd.DataFrame(daily, index=grid)
    returns = closes.pct_change(fill_method=None)
    visible = returns.where(active.shift(1, fill_value=False))
    market = visible.mean(axis=1).where(visible.count(axis=1) >= 60)
    for date in market.dropna().index:
        prior = schedule["days"][(date - DAY).date().isoformat()]["pairs"]
        sampled = returns.loc[date, prior].dropna().tolist()
        assert len(sampled) >= 60 and np.isclose(fsum(sampled) / len(sampled), market.at[date], atol=1e-14, rtol=0)
    asset_close = closes.drop(columns=BTC)
    panel = {"close": asset_close}
    for role, reference in (("market_return", market), ("btc_return", returns[BTC])):
        panel[role] = pd.DataFrame({pair: reference for pair in asset_close.columns}, index=grid)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {}
    midpoint = decisions[len(decisions) // 2]
    for name in MODELS:
        values = registry.compute(name, panel)
        prefixed = registry.compute(name, {key: frame.loc[:midpoint] for key, frame in panel.items()})
        pd.testing.assert_frame_equal(prefixed, values.loc[:midpoint], check_exact=True)
        scores[name] = values.loc[decisions].where(active.loc[decisions, values.columns])
    eligible = scores[ALPHA].notna() & scores[CONTROL[0]].notna() & scores[CONTROL[1]].notna()
    clocks = decisions[eligible.sum(axis=1).ge(40)]
    scores = {name: values.where(eligible).loc[clocks] for name, values in scores.items()}
    gross, funding, settlements = {}, {}, 0
    for pair in eligible:
        dates = clocks[eligible.loc[clocks, pair]]
        if len(dates):
            gross[pair], funding[pair], count = quote_labels(reader, pair, dates)
            settlements += count
    quotes = {name: pd.DataFrame(rows, index=clocks).reindex(columns=eligible.columns)
              for name, rows in (("gross", gross), ("funding", funding))}
    return scores, quotes, {"reads": dict(reader.calls), "eligible_clocks": len(clocks),
                            "market_reference_days": int(market.notna().sum()),
                            "prefix_checks": len(MODELS), "funding_cash_recomputations": settlements}


def admission(cases):
    pooled = cases["pooled"]["native"]["with_funding"]
    prediction = pooled[ALPHA]["ic_mean"] > max(.03, *(pooled[name]["ic_mean"] for name in CONTROL))
    yearly = all(cases[year]["native"]["with_funding"][ALPHA]["ic_mean"] > 0
                 and len(cases[year]["matched_economic_dates"]) >= 30 for year in YEARS)
    outcomes = {}
    for side in ("long", "short"):
        checks = {"pooled_ic": prediction, "annual_ic_and_coverage": yearly}
        for fee in map(str, COSTS):
            reference = cases["pooled"]["by_cost_bp"][fee]
            a = reference[ALPHA][side]
            checks[f"tails_{fee}bp"] = all(a["up_5pct"] > reference[n][side]["up_5pct"]
                                            and a["down_5pct"] <= reference[n][side]["down_5pct"] for n in CONTROL)
            for year in YEARS:
                f = cases[year]["by_cost_bp"][fee]
                checks[f"mean_{year}_{fee}bp"] = f[ALPHA][side]["mean"] > max(0, *(f[n][side]["mean"] for n in CONTROL))
        outcomes[side] = {"advance": all(checks.values()), "checks": checks}
    return outcomes


def main():
    gate = receipt(GATE)
    reference = read(checked(gate))
    assert reference["checked_full_native_runner_and_sources"]
    files = [Path(__file__), *(HERE / n for n in ("salience.py", "source.pdf", "source_review.json", "protocol.json")),
             HERE.parent / "crypto_downside_beta_20261126_v1/study.py",
             HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
             HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             *(AGENT / path for path in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                      "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py",
                      "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    freeze_path = HERE / "freeze.json"
    freeze = {"files": [receipt(path) for path in files], "market_gate": gate, "manifest": reference["manifest"],
              "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
              "results_observed_at_freeze": False}
    if freeze_path.exists():
        assert read(freeze_path) == freeze
    else:
        write(freeze_path, freeze)
    scores, labels, coverage = prepare(reference["manifest"])
    root = HERE / "diagnostics"
    root.mkdir()
    index = scores[ALPHA].index
    results = {}
    for period in (*YEARS, "pooled"):
        clocks = index if period == "pooled" else index[index.year == int(period)]
        results[period] = evaluate(root / period, {n: frame.loc[clocks] for n, frame in scores.items()},
                                   {n: frame.loc[clocks] for n, frame in labels.items()})
        print(period, len(results[period]["matched_economic_dates"]), flush=True)
    outcome = admission(results)
    write(HERE / "result.json", {"freeze": receipt(freeze_path), "coverage": coverage, "periods": results,
                                 "admission": outcome, "native_factor_analysis_runs": 18,
                                 "funded_accounts": 0, "orders_enabled": False})
    print(outcome, flush=True)


if __name__ == "__main__":
    main()
