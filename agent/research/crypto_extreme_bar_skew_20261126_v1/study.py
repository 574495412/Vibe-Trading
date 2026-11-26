"""Test the largest positive bar's skew contribution on funded daily labels."""

from math import fsum, log, sqrt
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, FUNDING_LIMIT, GATE, IndependentShardRead, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


START = pd.Timestamp("2025-01-01", tz="UTC")
YEARS = ("2025", "2026")
COUNT = DAY // DELAY
CANDIDATE = "core_crypto_extreme_positive_skew"
CONTROLS = ("core_crypto_extreme_max_control", "core_crypto_extreme_full_skew_control",
            "core_crypto_extreme_day_reversal_control")
MODELS = (CANDIDATE, *CONTROLS)
FIELDS = ("close", "prior_close", "maximum", "largest_skew", "total_skew")


def moments(closes, decisions):
    grid = pd.date_range(decisions[0] - DAY - DELAY, decisions[-1] - DELAY, freq=DELAY).as_unit("ns")
    values = closes.reindex(grid).to_numpy()
    returns = np.diff(np.log(values)).reshape(len(decisions), COUNT)
    variance = np.square(returns).sum(axis=1)
    valid = np.isfinite(variance) & (variance > 0)
    maximum = np.maximum(returns.max(axis=1), 0)
    scale = np.full(len(decisions), np.nan)
    scale[valid] = sqrt(COUNT) / variance[valid] ** 1.5
    rows = pd.DataFrame(dict(zip(FIELDS, (values[COUNT::COUNT], values[:-1:COUNT], maximum,
                    scale * maximum ** 3, scale * (returns ** 3).sum(axis=1)), strict=True)), index=decisions)
    return rows.where(pd.Series(valid, index=decisions), axis=0)


def verify_moments(tape, decisions, rows):
    prefix = decisions[:len(decisions) // 2]
    pd.testing.assert_frame_equal(moments(tape.loc[:prefix[-1] - DELAY], prefix), rows.loc[prefix], check_exact=True)
    retained = rows.close.dropna().index
    if not len(retained):
        return 0
    witnesses = retained[sorted({0, len(retained) // 2, len(retained) - 1})]
    for t in witnesses:
        times = pd.date_range(t - DAY - DELAY, t - DELAY, freq=DELAY).as_unit("ns")
        points = tape.loc[times].tolist()
        sample = [log(b / a) for a, b in zip(points, points[1:])]
        total = fsum(x * x for x in sample)
        highest = max(0, *sample)
        denom = sqrt(len(sample)) / total ** 1.5
        estimate = (points[-1], points[0], highest, denom * highest ** 3, denom * fsum(x ** 3 for x in sample))
        np.testing.assert_allclose(rows.loc[t].to_numpy(), estimate, rtol=1e-10, atol=1e-12)
    return len(witnesses)


def funded_cash(events, price, clocks):
    rates = events.set_index("date")["funding_rate"]
    full = rates.index.as_unit("ns")
    assert full.is_unique and full.is_monotonic_increasing and full.equals(full.floor("h"))
    observed = rates.to_numpy() * price.reindex(full).to_numpy()
    times = full.asi8
    starts, ends = ((clocks + offset).as_unit("ns").asi8 for offset in (DELAY, DAY + DELAY))
    left, right = (np.searchsorted(times, points, side="right") for points in (starts, ends))
    has_cash = right > left
    rows = np.flatnonzero(has_cash)
    lo, hi = left[rows], right[rows]
    limit = FUNDING_LIMIT.value
    gaps = np.r_[False, np.diff(times) > limit] if len(times) else np.array([], dtype=bool)
    gaps_seen = np.r_[0, gaps.cumsum()]
    known = np.isfinite(observed)
    count = np.r_[0, known.cumsum()]
    complete = ((times[lo] - starts[rows] <= limit) & (ends[rows] - times[hi - 1] <= limit)
                & (gaps_seen[hi] == gaps_seen[lo + 1]) & (count[hi] - count[lo] == hi - lo))
    positions = rows[complete]
    sums = np.r_[0.0, np.where(known, observed, 0).cumsum()]
    answer = np.full(len(clocks), np.nan)
    answer[positions] = sums[right[positions]] - sums[left[positions]]
    for i in positions:
        np.testing.assert_allclose(answer[i], fsum(observed[left[i]:right[i]]), rtol=1e-10, atol=1e-9)
    return pd.Series(answer, index=clocks), len(positions)


def prepare(source):
    manifest = read(checked(source))
    schedule = read(checked(manifest["schedule"]))
    stop = pd.Timestamp(manifest["stop_exclusive"])
    decisions = pd.date_range(START, stop - DAY - DELAY, freq="D").as_unit("ns")
    members = [schedule["days"][t.date().isoformat()] for t in decisions]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < clock
               for clock, row in zip(decisions, members, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in members], index=decisions).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(source)
    fields = {name: {} for name in FIELDS}
    labels = {name: {} for name in ("gross", "funding")}
    checks = {"exact_day_formula_audits": 0, "settlement_window_audits": 0, "causal_prefixes": 0}
    for pair in active:
        trade = reader(pair, "5m-futures")
        close = positive_series(trade, "close", positive_volume=True)
        daily = moments(close, decisions)
        checks["exact_day_formula_audits"] += verify_moments(close, decisions, daily)
        checks["causal_prefixes"] += 1
        ready = active[pair] & daily.close.notna()
        for name in FIELDS:
            fields[name][pair] = daily[name].where(ready)
        if not ready.any():
            continue
        clocks = decisions[ready]
        opening = positive_series(trade, "open", positive_volume=True)
        entry = opening.reindex(clocks + DELAY).set_axis(clocks)
        exit_ = opening.reindex(clocks + DAY + DELAY).set_axis(clocks)
        marks = positive_series(reader(pair, "1h-mark"), "open")
        payouts, count = funded_cash(reader(pair, "1h-funding_rate"), marks, clocks)
        checks["settlement_window_audits"] += count
        labels["gross"][pair] = exit_.div(entry).sub(1)
        labels["funding"][pair] = payouts.div(entry)
    panel = {name: pd.DataFrame(rows, index=decisions) for name, rows in fields.items()}
    ready = panel["close"].count(axis=1).ge(40)
    target = {name: pd.DataFrame(rows, index=decisions).reindex(columns=active.columns).loc[ready]
              for name, rows in labels.items()}
    return {name: table.loc[ready] for name, table in panel.items()}, target, {
        **checks, "decision_days": len(decisions), "eligible_days": int(ready.sum()), "reads": dict(reader.calls),
    }


def gate(results):
    base = results["pooled"]["native"]["with_funding"]
    shared = {"pooled_ic": base[CANDIDATE]["ic_mean"] > max(.03, *(base[n]["ic_mean"] for n in CONTROLS)),
              "annual_ic_and_support": all(results[y]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0
                  and len(results[y]["matched_economic_dates"]) >= 250 for y in YEARS)}
    outputs = {}
    for side in ("long", "short"):
        checks = dict(shared)
        for bps in map(str, COSTS):
            values = results["pooled"]["by_cost_bp"][bps]
            a = values[CANDIDATE][side]
            checks[f"tails_{bps}bp"] = all(a["up_5pct"] > values[n][side]["up_5pct"]
                 and a["down_5pct"] <= values[n][side]["down_5pct"] for n in CONTROLS)
            for year in YEARS:
                row = results[year]["by_cost_bp"][bps]
                checks[f"mean_{year}_{bps}bp"] = row[CANDIDATE][side]["mean"] > max(0, *(row[n][side]["mean"] for n in CONTROLS))
        outputs[side] = {"advance": all(checks.values()), "checks": checks}
    return outputs


def main():
    data_gate = receipt(GATE)
    parent = read(checked(data_gate))
    assert parent["checked_full_native_runner_and_sources"]
    history = FT / "research/crypto/signed_jump_native_20261114_v1"
    files = [HERE / "protocol.json", Path(__file__), history / "protocol.json", history / "predictive_results.json",
             HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
             HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    path = HERE / "freeze.json"
    freeze = {"files": [receipt(file) for file in files], "native_market_gate": data_gate, "manifest": parent["manifest"],
              "git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
              "economics_observed_at_freeze": False}
    if path.exists():
        assert read(path) == freeze
    else:
        write(path, freeze)
    panel, target, coverage = prepare(parent["manifest"])
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {n: registry.compute(n, panel) for n in MODELS}
    output = HERE / "diagnostics"
    output.mkdir()
    all_times = panel["close"].index
    sections = {}
    for year in (*YEARS, "pooled"):
        times = all_times if year == "pooled" else all_times[all_times.year == int(year)]
        sections[year] = evaluate(output / year, {n: frame.loc[times] for n, frame in scores.items()},
                                  {n: frame.loc[times] for n, frame in target.items()})
        print(year, len(sections[year]["matched_economic_dates"]), flush=True)
    verdict = gate(sections)
    write(HERE / "result.json", {"freeze": receipt(path), "coverage": coverage, "sections": sections,
                                 "diagnostics": 24, "admission": verdict, "funded_accounts": 0, "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
