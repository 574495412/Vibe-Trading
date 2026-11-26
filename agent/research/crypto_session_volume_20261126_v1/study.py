"""Evaluate same-slot relative-volume momentum using native factor diagnostics."""

from math import fsum
from pathlib import Path
from statistics import median
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DELAY, FUNDING_LIMIT, GATE, IndependentShardRead, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


BLOCK = pd.Timedelta(hours=4)
START = pd.Timestamp("2025-01-01T04:00:00Z")
YEARS = ("2025", "2026")
CANDIDATE = "core_crypto_session_volume_momentum"
CONTROLS = ("core_crypto_session_price_momentum", "core_crypto_regular_volume_momentum")
MODELS = (CANDIDATE, *CONTROLS)
FIELDS = ("open", "close", "volume", "same_slot_median", "all_slot_median")


def features(frame, clocks):
    grid = pd.date_range(clocks[0] - pd.Timedelta(days=28), clocks[-1], freq=BLOCK).as_unit("ns")
    complete = pd.DataFrame({name: positive_series(frame, name, positive_volume=True).shift(freq=BLOCK)
                             for name in ("open", "close", "volume")}).reindex(grid)
    volume = complete.volume.where(complete.notna().all(axis=1))
    complete["all_slot_median"] = volume.shift().rolling(28 * 6, min_periods=84).median()
    complete["same_slot_median"] = volume.groupby(grid.hour).transform(
        lambda slot: slot.shift().rolling(28, min_periods=14).median(),
    )
    values = complete.reindex(clocks)
    return values.where(values.notna().all(axis=1), axis=0)


def verify_features(frame, clocks, result):
    first_half = clocks[:len(clocks) // 2]
    prefix = frame.loc[frame.date <= first_half[-1] - BLOCK]
    pd.testing.assert_frame_equal(features(prefix, first_half), result.loc[first_half], check_exact=True)
    valid = result.dropna().index
    if not len(valid):
        return 0
    raw = frame.set_index("date")
    picks = valid[sorted({0, len(valid) // 2, len(valid) - 1})]
    for clock in picks:
        first = clock - BLOCK
        chosen = raw.loc[first, ["open", "close", "volume"]].to_numpy(dtype=float)
        history = raw.loc[(raw.index >= first - pd.Timedelta(days=28)) & (raw.index < first),
                          ["open", "close", "volume"]]
        valid_history = history.loc[np.isfinite(history).all(axis=1) & history.gt(0).all(axis=1)]
        same = valid_history.loc[valid_history.index.hour == first.hour, "volume"]
        assert len(same) >= 14 and len(valid_history) >= 84
        np.testing.assert_array_equal(result.loc[clock, list(FIELDS)].to_numpy(),
                                      [*chosen, median(same), median(valid_history.volume)])
    return len(picks)


def settlement_cash(events, marks, clocks):
    rates = events.set_index("date").funding_rate
    times = rates.index.as_unit("ns")
    assert times.is_unique and times.is_monotonic_increasing and times.equals(times.floor("h"))
    assert np.isfinite(rates).all()
    observed = rates.to_numpy() * marks.reindex(times).to_numpy()
    known = np.isfinite(observed)
    starts, ends = clocks + DELAY, clocks + BLOCK + DELAY
    left = times.searchsorted(starts, side="right")
    right = times.searchsorted(ends, side="right")
    next_at_end = times.searchsorted(ends, side="left")
    eligible = np.flatnonzero((left > 0) & (next_at_end < len(times)))
    previous = left[eligible] - 1
    following = next_at_end[eligible]
    bad_gaps = np.r_[0, 0, (np.diff(times.asi8) > FUNDING_LIMIT.value).cumsum()]
    bad_marks = np.r_[0, (~known).cumsum()]
    covered = ((bad_gaps[following + 1] == bad_gaps[previous + 1])
               & (bad_marks[right[eligible]] == bad_marks[left[eligible]]))
    accepted = eligible[covered]
    sums = np.r_[0.0, np.where(known, observed, 0).cumsum()]
    answer = np.full(len(clocks), np.nan)
    answer[accepted] = sums[right[accepted]] - sums[left[accepted]]
    checks = 0
    for i in accepted[::max(1, len(accepted) // 5)]:
        inside = (times > starts[i]) & (times <= ends[i])
        assert inside.sum() == right[i] - left[i]
        np.testing.assert_allclose(answer[i], fsum(observed[inside]), rtol=1e-10, atol=1e-8)
        checks += 1
    return pd.Series(answer, index=clocks), checks


def prepare(manifest):
    source = read(checked(manifest))
    stop = pd.Timestamp(source["stop_exclusive"])
    clocks = pd.date_range(START, stop - BLOCK - DELAY, freq="8h").as_unit("ns")
    clocks = clocks[clocks.year == (clocks + BLOCK + DELAY).year]
    schedule = read(checked(source["schedule"]))["days"]
    days = [schedule[clock.date().isoformat()] for clock in clocks]
    assert all(len(set(day["pairs"])) == 80 and pd.Timestamp(day["latest_input_close"]) < clock
               for day, clock in zip(days, clocks, strict=True))
    active = pd.DataFrame([dict.fromkeys(day["pairs"], True) for day in days], index=clocks).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest)
    panel = {name: {} for name in FIELDS}
    labels = {name: {} for name in ("gross", "funding")}
    coverage = {"prefix_checks": 0, "formula_witnesses": 0, "settlement_witnesses": 0, "candidate_clocks": len(clocks)}
    for pair in active:
        native = reader(pair, "4h-futures")
        assert native.date.dt.floor("4h").eq(native.date).all()
        scored = features(native, clocks)
        coverage["formula_witnesses"] += verify_features(native, clocks, scored)
        coverage["prefix_checks"] += 1
        ready = active[pair] & scored.close.notna()
        for name in FIELDS:
            panel[name][pair] = scored[name].where(ready)
        if not ready.any():
            continue
        selected = clocks[ready]
        opens = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
        entry = opens.reindex(selected + DELAY).set_axis(selected)
        exit_ = opens.reindex(selected + BLOCK + DELAY).set_axis(selected)
        marks = positive_series(reader(pair, "1h-mark"), "open")
        cash, checks = settlement_cash(reader(pair, "1h-funding_rate"), marks, selected)
        coverage["settlement_witnesses"] += checks
        labels["gross"][pair] = exit_.div(entry).sub(1)
        labels["funding"][pair] = cash.div(entry)
    panel = {name: pd.DataFrame(data, index=clocks) for name, data in panel.items()}
    common = panel["close"].count(axis=1).ge(40)
    outcome = {name: pd.DataFrame(data, index=clocks).reindex(columns=active.columns).loc[common]
               for name, data in labels.items()}
    coverage.update({"reads": dict(reader.calls), "covered_clocks": int(common.sum())})
    return {name: data.loc[common] for name, data in panel.items()}, outcome, coverage


def admission(sections):
    pooled = sections["pooled"]["native"]["with_funding"]
    shared = {
        "pooled_ic": pooled[CANDIDATE]["ic_mean"] > max(.03, *(pooled[name]["ic_mean"] for name in CONTROLS)),
        "annual_ic_and_support": all(sections[y]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0
                                     and len(sections[y]["matched_economic_dates"]) >= 700 for y in YEARS),
    }
    verdicts = {}
    for side in ("long", "short"):
        flags = dict(shared)
        for bps in map(str, COSTS):
            basis = sections["pooled"]["by_cost_bp"][bps]
            row = basis[CANDIDATE][side]
            flags[f"tails_{bps}bp"] = all(row["up_5pct"] > basis[n][side]["up_5pct"]
                                          and row["down_5pct"] <= basis[n][side]["down_5pct"] for n in CONTROLS)
            for year in YEARS:
                annual = sections[year]["by_cost_bp"][bps]
                flags[f"mean_{year}_{bps}bp"] = annual[CANDIDATE][side]["mean"] > max(
                    0, *(annual[n][side]["mean"] for n in CONTROLS),
                )
        verdicts[side] = {"advance": all(flags.values()), "checks": flags}
    return verdicts


def main():
    source = receipt(GATE)
    validated = read(checked(source))
    assert validated["checked_full_native_runner_and_sources"]
    files = [HERE / "protocol.json", Path(__file__), AGENT.parent / "pyproject.toml",
             *(HERE / path for path in ("freeze_audit_column_order_attempt.json", "study_audit_column_order_attempt.py",
                                        "audit_column_order_attempt.json")),
             HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
             HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / path for path in ("src/skills/factor-research/SKILL.md", "src/factors/registry.py",
                                         "src/factors/factor_analysis_core.py", "src/tools/factor_analysis_tool.py")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    frozen = HERE / "freeze.json"
    plan = {"files": [receipt(path) for path in files], "native_market_gate": source,
            "manifest": validated["manifest"], "economics_observed_at_freeze": False,
            "git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip()}
    if frozen.exists():
        assert plan == read(frozen)
    else:
        write(frozen, plan)
    panel, labels, coverage = prepare(validated["manifest"])
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel) for name in MODELS}
    masks = [score.notna() for score in scores.values()]
    assert all(mask.equals(masks[0]) for mask in masks)
    output = HERE / "diagnostics"
    output.mkdir()
    sections = {}
    clocks = panel["close"].index
    for year in (*YEARS, "pooled"):
        selected = clocks if year == "pooled" else clocks[clocks.year == int(year)]
        sections[year] = evaluate(output / year, {name: score.loc[selected] for name, score in scores.items()},
                                  {name: label.loc[selected] for name, label in labels.items()})
        print(year, len(sections[year]["matched_economic_dates"]), flush=True)
    verdict = admission(sections)
    write(HERE / "result.json", {"freeze": receipt(frozen), "coverage": coverage, "sections": sections,
                                 "diagnostics": 18, "admission": verdict, "funded_accounts": 0,
                                 "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
