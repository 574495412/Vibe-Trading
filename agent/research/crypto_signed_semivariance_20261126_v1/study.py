"""Evaluate signed realized semivariance on archived Binance perpetuals."""

from math import fsum, log
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_dvol_beta_20261126_v1.study import PLANS
from crypto_panic_rebound_20261126_v1.study import DELAY, symbol_file
from perp_discount_reversal_20261126_v1.study import (
    AGENT, Registry, checked, native_review, price_input, read, receipt, summarize_tail, write,
)


DAY = pd.Timedelta(days=1)
BARS_PER_DAY = int(DAY / DELAY)
TAIL_SIZE = 8
COSTS = (15, 8)
CANDIDATE = "core_signed_semivariance"
CONTROLS = ("core_semivariance_reversal_control", "core_semivariance_total_control")
MODELS = (CANDIDATE, *CONTROLS)
SIDES = {"long": 1, "short": -1}


def day_inputs(closes, dates):
    grid = pd.date_range(dates[0] - DAY - DELAY, dates[-1] - DELAY, freq=DELAY)
    prices = closes.reindex(grid).to_numpy()
    returns = np.diff(np.log(prices)).reshape(len(dates), BARS_PER_DAY)
    ups = np.square(np.maximum(returns, 0)).sum(axis=1)
    downs = np.square(np.minimum(returns, 0)).sum(axis=1)
    valid = np.isfinite(ups + downs) & ((ups + downs) > 0)
    return pd.DataFrame({
        "close": prices[BARS_PER_DAY::BARS_PER_DAY],
        "prior_close": prices[:-1:BARS_PER_DAY],
        "up_variance": ups,
        "down_variance": downs,
    }, index=dates).where(pd.Series(valid, index=dates), axis=0)


def check_day_inputs(closes, dates, values):
    boundary = len(dates) // 2
    prefix_dates = dates[:boundary]
    prefix = day_inputs(closes.loc[:prefix_dates[-1] - DELAY], prefix_dates)
    pd.testing.assert_frame_equal(values.loc[prefix_dates], prefix, check_exact=True)
    allowed = values["close"].dropna().index
    if not len(allowed):
        return 0
    checked_dates = allowed[sorted({0, len(allowed) // 2, len(allowed) - 1})]
    for clock in checked_dates:
        interval = pd.date_range(clock - DAY - DELAY, clock - DELAY, freq=DELAY)
        points = closes.loc[interval].to_numpy()
        changes = [log(after) - log(before) for before, after in zip(points, points[1:])]
        expected = [points[-1], points[0], fsum(v * v for v in changes if v > 0),
                    fsum(v * v for v in changes if v < 0)]
        np.testing.assert_allclose(values.loc[clock], expected, rtol=2e-10, atol=5e-15)
    return len(checked_dates)


def prepare(plan):
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    dates = pd.date_range(start, stop - DAY - DELAY, freq="D")
    schedule = read(checked(plan["historical_schedule"]))["days"]
    sources = read(checked(plan["data_receipts"]))
    members = []
    for clock in dates:
        row = schedule[clock.date().isoformat()]
        assert pd.Timestamp(row["latest_input_close"]) < clock
        assert len(row["pairs"]) == len(set(row["pairs"])) == 80
        members.append(dict.fromkeys(row["pairs"], True))
    membership = pd.DataFrame(members, index=dates).sort_index(axis=1).eq(True)
    assert membership.sum(axis=1).eq(80).all()
    fields = {name: {} for name in ("close", "prior_close", "up_variance", "down_variance")}
    labels, input_paths = {}, {}
    checks = 0
    for pair in membership:
        key = symbol_file(pair, "5m")
        source = {"path": str(Path(plan["datadir"]) / key), "sha256": sources[key]}
        frame = price_input(checked(source), ["open", "close", "volume"])
        input_paths[pair] = source
        frame.index = frame.index.as_unit("ns")
        assert frame.index.equals(frame.index.floor("5min"))
        observed = frame["volume"].gt(0) & np.isfinite(frame["volume"])
        closes = frame["close"].where(observed & frame["close"].gt(0) & np.isfinite(frame["close"]))
        opens = frame["open"].where(observed & frame["open"].gt(0) & np.isfinite(frame["open"]))
        inputs = day_inputs(closes, dates)
        checks += check_day_inputs(closes, dates, inputs)
        inputs = inputs.where(membership[pair], axis=0)
        for name in fields:
            fields[name][pair] = inputs[name]
        entry = opens.reindex(dates + DELAY).set_axis(dates)
        exit_ = opens.reindex(dates + DAY + DELAY).set_axis(dates)
        labels[pair] = exit_.div(entry).sub(1).where(inputs["close"].notna())
    panel = {name: pd.DataFrame(values, index=dates) for name, values in fields.items()}
    valid = panel["close"].notna()
    target = pd.DataFrame(labels, index=dates)
    qualified = valid.sum(axis=1).ge(40)
    panel = {key: values.loc[qualified] for key, values in panel.items()}
    return panel, target.loc[qualified], {
        "possible_dates": len(dates), "qualified_dates": int(qualified.sum()),
        "score_cells": int(valid.loc[qualified].sum().sum()),
        "available_label_cells": int(target.loc[qualified].notna().sum().sum()),
        "successful_prefix_checks": len(input_paths), "independent_semivariance_checks": checks,
        "prices": input_paths,
    }


def selections(scores, labels):
    picked = {factor: {side: [] for side in SIDES} for factor in scores}
    matched_dates = []
    for clock, outcomes in labels.iterrows():
        selected = {}
        for factor, frame in scores.items():
            row = frame.loc[clock].dropna()
            ranks = {
                "long": row.nlargest(TAIL_SIZE, keep="first").index,
                "short": row.nsmallest(TAIL_SIZE, keep="first").index,
            }
            assert ranks["long"].intersection(ranks["short"]).empty
            selected[factor] = {side: outcomes.loc[index].to_numpy() for side, index in ranks.items()}
        if not all(len(values) == TAIL_SIZE and np.isfinite(values).all()
                   for sides in selected.values() for values in sides.values()):
            continue
        matched_dates.append(clock.isoformat())
        for factor, sides in selected.items():
            for side, values in sides.items():
                picked[factor][side].extend(values)
    return matched_dates, picked


def economic_labels(samples, side, cost):
    # Charge both fills on traded notional, dividing by entry cash inclusive of its fee.
    fee = cost / 10000
    gross = SIDES[side] * samples
    fees = fee * (2 + samples)
    return (gross - fees) / (1 + fee)


def summarize(samples, side, cost):
    net = economic_labels(np.asarray(samples), side, cost)
    stats = summarize_tail(net.tolist())
    stats["mean"] = float(net.mean())
    return stats


def summarize_selections(picked):
    return {str(cost): {
        factor: {side: summarize(samples, side, cost) for side, samples in sides.items()}
        for factor, sides in picked.items()
    } for cost in COSTS}


def native_checks(path, target_path, native):
    assert native["status"] == "ok", native
    observed = pd.read_csv(path / "ic_series.csv", index_col=0)
    scores = pd.read_csv(path / "factor.csv.gz", index_col=0)
    target = pd.read_csv(target_path, index_col=0)
    assert target.index.equals(scores.index) and target.columns.equals(scores.columns)
    expected = {}
    for clock, row in scores.iterrows():
        outcome = target.loc[clock]
        valid = row.notna() & outcome.notna()
        if valid.sum() >= 5 and row[valid].nunique() > 1 and outcome[valid].nunique() > 1:
            expected[clock] = spearmanr(row[valid], outcome[valid]).statistic
    assert list(expected) == observed.index.tolist()
    np.testing.assert_allclose(list(expected.values()), observed["IC"], rtol=0, atol=1e-10)
    return len(observed)


def gate(results):
    full = results["all"]
    pooled = full["native"]
    pooled_ic = pooled[CANDIDATE]["ic_mean"]
    shared = {
        "pooled_predictive_power": pooled_ic > max(.03, *(pooled[name]["ic_mean"] for name in CONTROLS)),
        "yearly_sign": all(results[year]["native"][CANDIDATE]["ic_mean"] > 0 for year in PLANS),
        "yearly_coverage": all(len(results[year]["matched_dates"]) >= 100 for year in PLANS),
    }
    by_side = {}
    for side in SIDES:
        flags = {}
        for cost in map(str, COSTS):
            for year in PLANS:
                cohort = results[year]["by_cost_bp"][cost]
                flags[f"{year}_{cost}bp_mean"] = cohort[CANDIDATE][side]["mean"] > max(
                    0, *(cohort[name][side]["mean"] for name in CONTROLS)
                )
            cohort = full["by_cost_bp"][cost]
            tail = cohort[CANDIDATE][side]
            flags[f"all_{cost}bp_positive_tail"] = tail["up_5pct"] > max(
                cohort[name][side]["up_5pct"] for name in CONTROLS)
            flags[f"all_{cost}bp_negative_tail"] = tail["down_5pct"] <= cohort[CONTROLS[0]][side]["down_5pct"]
        by_side[side] = {"passed": all(shared.values()) and all(flags.values()), "checks": flags}
    return {"shared": shared, "by_side": by_side, "advance": any(item["passed"] for item in by_side.values())}


def main():
    sources = [Path(__file__), HERE / "protocol.json", HERE / "source.pdf", HERE / "source_read.json",
               AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
               AGENT / "src/tools/factor_analysis_tool.py", AGENT / "src/tools/doc_reader_tool.py",
               AGENT / "src/skills/factor-research/SKILL.md", AGENT / "src/skills/strategy-dev-manager/SKILL.md",
               AGENT.parent / "pyproject.toml",
               *(HERE.parent / study / "study.py" for study in (
                   "crypto_panic_rebound_20261126_v1", "perp_discount_reversal_20261126_v1",
                   "crypto_dvol_beta_20261126_v1")),
               *sorted((HERE / "zoo/core").glob("*.py"))]
    anchor = HERE / "freeze.json"
    manifest = {"files": [receipt(path) for path in sources], "plans": {y: receipt(p) for y, p in PLANS.items()},
                "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                "economic_results_observed_at_freeze": False}
    if anchor.exists():
        assert read(anchor) == manifest
    else:
        write(anchor, manifest)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"], registry.health()

    prepared, coverage = {}, {}
    for year, plan in manifest["plans"].items():
        panel, labels, coverage[year] = prepare(read(checked(plan)))
        scores = {name: registry.compute(name, panel) for name in MODELS}
        assert all(frame.notna().equals(panel["close"].notna()) for frame in scores.values())
        prepared[year] = scores, labels
        print(year, {key: value for key, value in coverage[year].items() if key != "prices"}, flush=True)
    prepared["all"] = (
        {name: pd.concat([scores[name] for scores, _ in prepared.values()]).sort_index(axis=1) for name in MODELS},
        pd.concat([labels for _, labels in prepared.values()]).sort_index(axis=1),
    )
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    results = {}
    for year, (scores, labels) in prepared.items():
        folder = output / year
        folder.mkdir()
        quotes = folder / "labels.csv.gz"
        labels.to_csv(quotes, compression="gzip")
        native = {name: native_review(folder / name, frame, quotes) for name, frame in scores.items()}
        checks = sum(native_checks(folder / name, quotes, result) for name, result in native.items())
        dates, picked = selections(scores, labels)
        results[year] = {"native": native, "matched_dates": dates, "by_cost_bp": summarize_selections(picked),
                         "independent_rank_ic_checks": checks}
    write(HERE / "result.json", {"freeze": receipt(anchor), "coverage": coverage, "cohorts": results,
                                 "decision": gate(results), "native_factor_analysis_runs": len(results) * len(MODELS),
                                 "funded_accounts": 0, "orders_enabled": False})
    print(gate(results), flush=True)


if __name__ == "__main__":
    main()
