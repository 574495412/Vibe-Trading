"""Run Vibe-Trading's registered, frozen price/mark reversal diagnostics."""

import hashlib
import json
from math import log
from pathlib import Path
from statistics import median, stdev
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]
sys.path.insert(0, str(AGENT))

from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


FT = AGENT.parents[1] / "freqtrade"
PARENT = FT / "research/crypto/nfi80_online_baseline_20261125_v1/plan.json"
REFERENCE = "core_perp_selloff_control"
BASIS = "core_perp_mark_discount"
CANDIDATE = "core_discount_after_selloff"
FACTORS = (REFERENCE, BASIS, CANDIDATE)
FIELDS = ("open", "close", "mark_close", "traded_close")
HORIZONS = ("4h", "24h", "72h")
WINDOW = pd.Timedelta(hours=4)
DELAY = pd.Timedelta(minutes=5)


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def receipt(path):
    return {"path": str(path), "sha256": sha(path)}


def checked(record):
    path = Path(record["path"])
    if sha(path) != record["sha256"]:
        raise ValueError(f"Source hash changed for {path}")
    return path


def freeze(plan):
    governed = [
        HERE / "protocol.json", Path(__file__), HERE / "discount_signal.py", PARENT,
        AGENT / "src/skills/factor-research/SKILL.md",
        AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
        AGENT / "src/tools/factor_analysis_tool.py",
        *sorted((HERE / "zoo/core").glob("*.py")),
    ]
    value = {"files": [receipt(path) for path in governed],
             "data": plan["data_receipts"], "schedule": plan["historical_schedule"],
             "economics_observed_at_freeze": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        if read(anchor) != value:
            raise ValueError("Frozen protocol or implementation changed")
    else:
        write(anchor, value)


def price_input(path, fields):
    frame = pd.read_feather(path, columns=["date", *fields]).set_index("date")
    assert frame.index.is_monotonic_increasing and frame.index.is_unique
    assert str(frame.index.tz) == "UTC"
    return frame


def input_panels(plan, target):
    hashes = read(checked(plan["data_receipts"]))
    schedule = read(checked(plan["historical_schedule"]))
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    grid = pd.date_range(start - 42 * WINDOW, stop.floor("4h"), freq="4h")
    decisions = grid[grid >= start]
    pairs = sorted(plan["pairs"])
    assert pairs == sorted(schedule["union"])
    members = pd.DataFrame(
        [dict.fromkeys(schedule["days"][date.date().isoformat()]["pairs"], True) for date in decisions],
        index=decisions,
    ).reindex(columns=pairs).eq(True)
    assert members.sum(axis=1).eq(80).all()
    panels = {field: {} for field in FIELDS}
    outcome = {horizon: {} for horizon in HORIZONS}
    sources = {}
    for pair in pairs:
        stem = pair.replace("/", "_").replace(":", "_")
        paths = {}
        for tag in ("4h-futures", "5m-futures", "5m-mark"):
            key = f"futures/{stem}-{tag}.feather"
            sources[key] = {"path": str(Path(plan["datadir"]) / key), "sha256": hashes[key]}
            paths[tag] = checked(sources[key])
        four = price_input(paths["4h-futures"], ["open", "close", "volume"])
        trade = price_input(paths["5m-futures"], ["open", "close", "volume"])
        mark = price_input(paths["5m-mark"], ["close"])
        for field in ("open", "close"):
            panels[field][pair] = four[field].where(four.volume > 0).shift(freq=WINDOW).reindex(grid)
        panels["traded_close"][pair] = trade.close.where(trade.volume > 0).shift(freq=DELAY).reindex(grid)
        panels["mark_close"][pair] = mark.close.shift(freq=DELAY).reindex(grid)
        quote = trade.open.where(trade.volume > 0)
        entry = quote.reindex(decisions + DELAY).to_numpy()
        for horizon in HORIZONS:
            endpoint = decisions + DELAY + pd.Timedelta(horizon)
            exit_price = quote.reindex(endpoint).to_numpy()
            result = np.full(len(decisions), np.nan)
            usable = (entry > 0) & (exit_price > 0) & (endpoint <= stop)
            result[usable] = exit_price[usable] / entry[usable] - 1
            outcome[horizon][pair] = result
    panel = {key: pd.DataFrame(values, index=grid) for key, values in panels.items()}
    for value in panel.values():
        assert not ((value <= 0) | np.isinf(value)).any().any()
    labels = {horizon: pd.DataFrame(data, index=decisions).where(members)
              for horizon, data in outcome.items()}
    write(target / "inputs.json", {"market_files": sources, "daily_membership": plan["historical_schedule"],
                                  "contract_count": len(pairs), "active_pairs_per_decision": 80})
    return panel, members, labels


def independent_check(registry, panels, scores):
    """Recalculate individual cells and verify that dropping the future is inert."""
    horizon = len(panels["close"])
    for end in (horizon // 3, horizon // 2):
        prefix = {key: frame.iloc[:end] for key, frame in panels.items()}
        for name, frame in scores.items():
            pd.testing.assert_frame_equal(
                registry.compute(name, prefix), frame.iloc[:end], check_exact=True,
            )
    full = scores[CANDIDATE]
    checked_cells = 0
    maximum = 0.0
    for pair_index, pair in enumerate(full.columns):
        at = np.flatnonzero(full[pair].notna())
        for pick in at[np.linspace(0, len(at) - 1, 5, dtype=int)] if len(at) >= 5 else at:
            opens, closes, marks, trades = (
                panels[field].iloc[pick - 42:pick + 1, pair_index].tolist() for field in FIELDS
            )
            returns = [log(close / open_) for open_, close in zip(opens, closes, strict=True)]
            basis = [log(mark / trade) for mark, trade in zip(marks, trades, strict=True)]
            prior_risk = stdev(returns[:-1])
            prior_basis = max(median(abs(value) for value in basis[:-1]), 0.0001)
            price_score = max(-returns[-1], 0) / prior_risk
            basis_score = max(basis[-1], 0) / prior_basis
            expected = (price_score, basis_score, price_score * basis_score)
            actual = [scores[name].iat[pick, pair_index] for name in FACTORS]
            np.testing.assert_allclose(expected, actual, atol=1e-9, rtol=1e-11)
            maximum = max(maximum, np.max(np.abs(np.asarray(actual) - expected)))
            checked_cells += len(expected)
    return {"truncation_boundaries": 2, "scalar_reconciliations": checked_cells,
            "maximum_absolute_error": float(maximum)}


def evaluation_windows(index):
    split = pd.Timestamp("2026-07-01T00:00:00Z")
    daily = index[index.hour == 0]
    return {
        "24h_full": ("24h", daily),
        "24h_first": ("24h", daily[daily + DELAY + pd.Timedelta(days=1) <= split]),
        "24h_second": ("24h", daily[daily >= split]),
        "4h_full": ("4h", index),
        "72h_full": ("72h", daily[::3]),
    }


def native_review(path, factor, return_csv):
    path.mkdir(parents=True, exist_ok=True)
    factor_csv = path / "factor.csv.gz"
    factor.to_csv(factor_csv, compression="gzip")
    result = json.loads(FactorAnalysisTool().execute(
        factor_csv=str(factor_csv), return_csv=str(return_csv), output_dir=str(path), n_groups=5,
    ))
    write(path / "native_result.json", result)
    return result


def summarize_tail(values):
    if not values:
        return None
    sample = np.asarray(values)
    gains = np.sort(sample[sample > 0])
    return {
        "labels": len(sample), "up_5pct": float(np.mean(sample >= .05)),
        "down_5pct": float(np.mean(sample <= -.05)), "p10": float(np.quantile(sample, .1)),
        "median": float(np.median(sample)), "p90": float(np.quantile(sample, .9)),
        "top_five_fraction_of_positive_labels": float(gains[-5:].sum() / gains.sum()) if len(gains) else None,
    }


def tail_diagnostics(scores, returns):
    positive = {key: scores[key].where((scores[key] > 0) & returns.notna())
                for key in (CANDIDATE, REFERENCE)}
    clocks = returns.index[(positive[CANDIDATE].count(axis=1) >= 8) & (positive[REFERENCE].count(axis=1) >= 8)]
    selected = {key: [] for key in positive}
    shared = []
    for date in clocks:
        names = {key: list(values.loc[date].nlargest(8, keep="first").index)
                 for key, values in positive.items()}
        shared.append(len(set(names[CANDIDATE]) & set(names[REFERENCE])))
        for key, pairs in names.items():
            raw = returns.loc[date, pairs].to_numpy()
            selected[key].extend((1 + raw) * (1 - .0015) / (1 + .0015) - 1)
    return {"paired_dates": len(clocks), "shared_ranked_labels": sum(shared),
            **{key: summarize_tail(values) for key, values in selected.items()}}


def main():
    plan = read(PARENT)
    freeze(plan)
    target = HERE / "diagnostics"
    target.mkdir(exist_ok=False)
    panel, members, returns = input_panels(plan, target)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"]
    raw = {name: registry.compute(name, panel) for name in FACTORS}
    validation = independent_check(registry, panel, raw)
    common = members & raw[CANDIDATE].reindex(members.index).notna()
    scores = {name: values.reindex(members.index).where(common) for name, values in raw.items()}
    windows = evaluation_windows(members.index)
    predictive = {name: {} for name in FACTORS}
    labels_by_window = {}
    for label, (horizon, dates) in windows.items():
        labels = returns[horizon].loc[dates].where(common.loc[dates])
        labels_by_window[label] = labels
        return_csv = target / f"{label}_returns.csv.gz"
        labels.to_csv(return_csv, compression="gzip")
        for name in FACTORS:
            predictive[name][label] = native_review(target / name / label, scores[name].loc[dates], return_csv)
        print("completed", label, flush=True)
    primary = [predictive[CANDIDATE][name] for name in ("24h_full", "24h_first", "24h_second")]
    labels = labels_by_window["24h_full"]
    tail = tail_diagnostics({name: scores[name].loc[labels.index] for name in FACTORS}, labels)
    candidate, control = tail[CANDIDATE], tail[REFERENCE]
    full_ic = primary[0].get("ic_mean", -1)
    checks = {
        "full_ic": full_ic > .03,
        "full_ir": primary[0].get("ir", -1) > .5,
        "full_positive_fraction": primary[0].get("ic_positive_ratio", 0) > .55,
        "full_observations": primary[0].get("ic_count", 0) >= 40,
        "both_segments_positive": all(result.get("ic_mean", -1) > 0 for result in primary[1:]),
        "better_than_both_controls": all(
            full_ic > predictive[name]["24h_full"].get("ic_mean", 1) for name in (REFERENCE, BASIS)
        ),
        "complete_native_primary": all(result["status"] == "ok" for result in primary),
        "enough_tail_dates": tail["paired_dates"] >= 40,
        "better_tail_without_weaker_median": bool(
            candidate and control and candidate["up_5pct"] > control["up_5pct"]
            and candidate["down_5pct"] <= control["down_5pct"] and candidate["median"] >= control["median"]
        ),
    }
    report = {"registry": registry.health(), "independent_score_checks": validation,
              "native_factor_analysis_calls": len(FACTORS) * len(windows), "predictive": predictive,
              "primary_tail": tail, "advance_checks": checks, "advance": all(checks.values()),
              "account_run_count": 0, "bench_run_count": 0, "orders_enabled": False}
    write(HERE / "result.json", report)
    print({name: [row.get("ic_mean") for row in predictive[name].values()] for name in FACTORS})
    print("advance", report["advance"], tail)


if __name__ == "__main__":
    main()
