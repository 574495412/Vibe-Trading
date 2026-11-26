"""Native cross-sectional tests of the 24-hour displayed return reference."""

from math import log
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_signed_semivariance_20261126_v1.study import (
    COSTS, SIDES, native_checks, selections, summarize_selections,
)
from crypto_dvol_beta_20261126_v1.study import PLANS as LONG_PLANS
from crypto_panic_rebound_20261126_v1.study import DELAY, symbol_file
from perp_discount_reversal_20261126_v1.study import (
    AGENT, FT, Registry, checked, native_review, price_input, read, receipt, write,
)


RESERVE = "2026_later"
POOLED = "pooled_primary"
PLANS = {
    **LONG_PLANS, RESERVE: FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
    / "registrations/fixed_boost_12-plan.json",
}
HOUR = pd.Timedelta(hours=1)
HORIZONS = ("1h", "4h")
LAGS = {"outgoing_hour_log_return": 24, "recent_hour_log_return": 1, "placebo_hour_log_return": 22}
CANDIDATE = "core_rolling_reference_24h"
CONTROLS = ("core_rolling_reference_recent_1h", "core_rolling_reference_placebo_22h")
MODELS = (CANDIDATE, *CONTROLS)


def features(completed_close, clocks):
    def sampled(delay):
        return completed_close.reindex(clocks - delay * HOUR).set_axis(clocks)
    values = {"close": sampled(0)}
    for field, delay in LAGS.items():
        values[field] = np.log(sampled(delay - 1).div(sampled(delay)))
    return pd.DataFrame(values, index=clocks)


def label_inputs(opens, clocks):
    entry = opens.reindex(clocks + DELAY).set_axis(clocks)
    return {
        h: opens.reindex(clocks + DELAY + pd.Timedelta(h)).set_axis(clocks).div(entry).sub(1)
        for h in HORIZONS
    }


def check_endpoints(raw, feature_frame, labels):
    supported = feature_frame.dropna().index
    if not len(supported):
        return 0
    checked_count = 0
    for clock in supported[sorted({0, len(supported) // 2, len(supported) - 1})]:
        for field, hours in LAGS.items():
            past = clock - hours * HOUR - DELAY
            newer = past + HOUR
            assert newer + DELAY <= clock
            expected = log(raw.at[newer, "close"]) - log(raw.at[past, "close"])
            np.testing.assert_allclose(feature_frame.at[clock, field], expected, rtol=0, atol=1e-14)
            checked_count += 1
        for horizon, values in labels.items():
            found = values.at[clock]
            if np.isfinite(found):
                entry = clock + DELAY
                exit_ = entry + pd.Timedelta(horizon)
                expected = (raw.at[exit_, "open"] - raw.at[entry, "open"]) / raw.at[entry, "open"]
                np.testing.assert_allclose(found, expected, rtol=0, atol=1e-14)
                checked_count += 1
    return checked_count


def prepare(plan):
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    grid = pd.date_range(start, stop - pd.Timedelta(HORIZONS[-1]) - DELAY, freq="4h")
    schedule = read(checked(plan["historical_schedule"]))["days"]
    daily = pd.DatetimeIndex(grid.normalize().unique())
    membership_rows = []
    for day in daily:
        row = schedule[day.date().isoformat()]
        assert pd.Timestamp(row["latest_input_close"]) < day
        assert len(row["pairs"]) == len(set(row["pairs"])) == 80
        membership_rows.append(dict.fromkeys(row["pairs"], True))
    members = pd.DataFrame(membership_rows, index=daily).sort_index(axis=1).eq(True)
    members = members.reindex(grid.normalize()).set_axis(grid)
    assert members.sum(axis=1).eq(80).all()
    inputs = read(checked(plan["data_receipts"]))

    panels = {field: {} for field in ("close", *LAGS)}
    outcomes = {horizon: {} for horizon in HORIZONS}
    receipts = {}
    endpoint_checks = 0
    mid = grid[len(grid) // 2]
    first_half = grid[grid <= mid]
    for pair in members:
        relative = symbol_file(pair, "5m")
        source = {"path": str(Path(plan["datadir"]) / relative), "sha256": inputs[relative]}
        market = price_input(checked(source), ["open", "close", "volume"])
        market.index = market.index.as_unit("ns")
        receipts[pair] = source
        assert market.index.equals(market.index.floor("5min"))
        positive_volume = market["volume"].gt(0) & np.isfinite(market["volume"])
        quotes = market[["open", "close"]].where(market[["open", "close"]].gt(0)
                                                  & np.isfinite(market[["open", "close"]]))
        quotes = quotes.where(positive_volume, axis=0)
        completed = quotes["close"].shift(freq=DELAY)
        factor_input = features(completed, grid)
        pd.testing.assert_frame_equal(features(completed.loc[:mid], first_half),
                                      factor_input.loc[first_half], check_exact=True)
        mask = factor_input.notna().all(axis=1) & members[pair]
        labels = label_inputs(quotes["open"], grid)
        gated = factor_input.where(mask, axis=0)
        endpoint_checks += check_endpoints(market, gated, labels)
        for field in panels:
            panels[field][pair] = gated[field]
        for horizon in HORIZONS:
            outcomes[horizon][pair] = labels[horizon].where(mask)
    feature_frames = {field: pd.DataFrame(columns, index=grid) for field, columns in panels.items()}
    needed = feature_frames["close"].count(axis=1).ge(40)
    admitted = {field: panel.loc[needed] for field, panel in feature_frames.items()}
    targets = {h: pd.DataFrame(columns, index=grid).loc[needed] for h, columns in outcomes.items()}
    return admitted, targets, {
        "possible_clocks": len(grid), "qualified_clocks": int(needed.sum()),
        "feature_cells": int(admitted["close"].count().sum()), "prefix_checks": len(receipts),
        "independent_endpoint_checks": endpoint_checks, "five_minute_sources": receipts,
    }


def evaluate(path, scores, targets):
    path.mkdir()
    shared = targets["1h"].notna() & targets["4h"].notna()
    results = {}
    for horizon, target in targets.items():
        folder = path / horizon
        folder.mkdir()
        store = folder / "labels.csv.gz"
        target.to_csv(store, compression="gzip")
        native = {model: native_review(folder / model, panel, store) for model, panel in scores.items()}
        confirms = sum(native_checks(folder / model, store, diagnostic) for model, diagnostic in native.items())
        dates, chosen = selections(scores, target.where(shared))
        results[horizon] = {"native": native, "rank_ic_reconciliation_rows": confirms,
                            "matched_dates": dates, "by_cost_bp": summarize_selections(chosen)}
    assert results["1h"]["matched_dates"] == results["4h"]["matched_dates"]
    return results


def gate(cohorts):
    pooled = cohorts[POOLED]["1h"]["native"]
    shared = {
        "one_hour_pooled": pooled[CANDIDATE]["ic_mean"] > max(.02, *(pooled[x]["ic_mean"] for x in CONTROLS)),
        "positive_ic_by_window": all(cohorts[y]["1h"]["native"][CANDIDATE]["ic_mean"] > 0 for y in PLANS),
        "matched_clock_coverage": all(len(cohorts[y]["1h"]["matched_dates"]) >= (60 if y == RESERVE else 1000)
                                      for y in PLANS),
    }
    by_side = {}
    for side in SIDES:
        flags = {}
        for cost in map(str, COSTS):
            for year in PLANS:
                for horizon in HORIZONS:
                    case = cohorts[year][horizon]["by_cost_bp"][cost]
                    flags[f"{year}_{horizon}_{cost}bp_mean"] = case[CANDIDATE][side]["mean"] > max(
                        0, *(case[control][side]["mean"] for control in CONTROLS)
                    )
            tails = cohorts[POOLED]["4h"]["by_cost_bp"][cost]
            candidate = tails[CANDIDATE][side]
            flags[f"pooled_{cost}bp_positive_tail"] = candidate["up_5pct"] > max(
                tails[control][side]["up_5pct"] for control in CONTROLS
            )
            flags[f"pooled_{cost}bp_negative_tail"] = candidate["down_5pct"] <= tails[CONTROLS[0]][side]["down_5pct"]
        by_side[side] = {"passed": all(shared.values()) and all(flags.values()), "checks": flags}
    return {"shared": shared, "by_side": by_side, "advance": any(item["passed"] for item in by_side.values())}


def main():
    inputs = [HERE / name for name in ("study.py", "protocol.json", "source.pdf", "source_read.json")]
    inputs += [HERE.parent / ancestor / "study.py" for ancestor in (
        "crypto_signed_semivariance_20261126_v1", "crypto_dvol_beta_20261126_v1",
        "crypto_panic_rebound_20261126_v1", "perp_discount_reversal_20261126_v1",
    )]
    inputs += [AGENT / name for name in (
        "src/factors/registry.py", "src/factors/factor_analysis_core.py",
        "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py",
        "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md",
    )]
    inputs += [AGENT.parent / "pyproject.toml", *sorted((HERE / "zoo/core").glob("*.py"))]
    path = HERE / "freeze.json"
    manifest = {"files": [receipt(source) for source in inputs], "plans": {y: receipt(p) for y, p in PLANS.items()},
                "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                "economics_observed_at_freeze": False}
    if path.exists():
        assert read(path) == manifest
    else:
        write(path, manifest)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"], registry.health()
    coverage, prepared = {}, {}
    for year, plan in manifest["plans"].items():
        panels, targets, coverage[year] = prepare(read(checked(plan)))
        scores = {model: registry.compute(model, panels) for model in MODELS}
        assert all(panel.notna().equals(panels["close"].notna()) for panel in scores.values())
        prepared[year] = scores, targets
        print(year, {k: v for k, v in coverage[year].items() if k != "five_minute_sources"}, flush=True)
    initial = [prepared[y] for y in LONG_PLANS]
    prepared[POOLED] = tuple({
        key: pd.concat([pair[i][key] for pair in initial]).sort_index(axis=1) for key in initial[0][i]
    } for i in (0, 1))
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    cohorts = {name: evaluate(output / name, scores, target) for name, (scores, target) in prepared.items()}
    decision = gate(cohorts)
    write(HERE / "result.json", {"freeze": receipt(path), "coverage": coverage, "cohorts": cohorts,
                                 "decision": decision, "native_factor_analysis_runs": len(cohorts) * len(MODELS) * len(HORIZONS),
                                 "funded_accounts": 0, "orders_enabled": False})
    print("advance", decision["advance"], flush=True)


if __name__ == "__main__":
    main()
