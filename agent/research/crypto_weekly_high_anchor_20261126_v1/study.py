"""Evaluate a weekly close anchor on funded-perpetual opportunity labels."""

from math import fsum
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_signed_semivariance_20261126_v1.study import COSTS, SIDES, native_checks
from perp_discount_reversal_20261126_v1.study import (
    AGENT, DELAY, FT, Registry, checked, native_review, read, receipt, summarize_tail, write,
)

sys.path.insert(0, str(FT))
from research.crypto.nfi80_extended_windows_20261126_v1.continuous_native_inputs import (
    IndependentShardRead,
)


GATE = FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_november_source_gate.json"
DAY = pd.Timedelta(days=1)
WEEK = 7 * DAY
FUNDING_LIMIT = pd.Timedelta(hours=9)
WARM_DAYS = 364
TAIL_SIZE = 8
YEARS = ("2024", "2025", "2026")
ANCHOR = "core_weekly_high_anchor"
CONTROLS = ("core_weekly_anchor_momentum_4w", "core_weekly_anchor_momentum_52w")
MODELS = (ANCHOR, *CONTROLS)


def exposures(close, clocks):
    calendar = pd.date_range(clocks[0] - WARM_DAYS * DAY, clocks[-1], freq="D").as_unit("ns")
    close = close.reindex(calendar)
    complete = close.rolling(WARM_DAYS + 1).count().eq(WARM_DAYS + 1).reindex(clocks)
    weekly_closes = close.reindex(pd.date_range(calendar[0], calendar[-1], freq="7D"))
    result = pd.DataFrame({
        "close": close.reindex(clocks),
        "trailing_high": weekly_closes.rolling(52).max().reindex(clocks),
        "four_week_open": close.reindex(clocks - 4 * WEEK).set_axis(clocks),
        "year_open": close.reindex(clocks - 52 * WEEK).set_axis(clocks),
    })
    return result.where(complete, axis=0)


def verify_exposure(close, values, clocks):
    middle = clocks[len(clocks) // 2]
    before = exposures(close.loc[:middle], clocks[clocks <= middle])
    pd.testing.assert_frame_equal(before, values.loc[before.index], check_exact=True)
    valid = values.dropna().index
    if not len(valid):
        return 0
    for date in valid[sorted({0, len(valid) // 2, len(valid) - 1})]:
        dates = pd.date_range(date - 51 * WEEK, date, freq="7D")
        expected = [close.at[date], max(close.loc[dates].tolist()), close.at[date - 4 * WEEK],
                    close.at[date - 52 * WEEK]]
        np.testing.assert_array_equal(values.loc[date].to_numpy(), expected)
    return len({0, len(valid) // 2, len(valid) - 1})


def funding_cash(events, mark_open, index):
    rates = events.set_index("date")["funding_rate"]
    assert rates.index.is_unique and rates.index.is_monotonic_increasing
    assert (rates.index == rates.index.floor("h")).all() and np.isfinite(rates).all()
    nominal = rates.index.as_unit("ns")
    rates.index = nominal
    p = mark_open.reindex(nominal)
    per_unit = (p * rates).to_numpy()
    boundaries = index + DELAY
    lo, hi = nominal.searchsorted(boundaries, side="right"), nominal.searchsorted(boundaries + WEEK, side="right")
    answer, verifies = [], 0
    for clock, end, begin_index, end_index in zip(boundaries, boundaries + WEEK, lo, hi, strict=True):
        times, cash = nominal[begin_index:end_index], per_unit[begin_index:end_index]
        known = bool(len(times)) and np.isfinite(cash).all() and max(
            times[0] - clock, end - times[-1], times.to_series().diff().dropna().max(),
        ) <= FUNDING_LIMIT
        if not known:
            answer.append(np.nan)
            continue
        total = float(cash.sum())
        explicit = rates.loc[(rates.index > clock) & (rates.index <= end)]
        truth = fsum(rate * mark_open.at[when] for when, rate in explicit.items())
        assert np.isclose(total, truth, rtol=0, atol=1e-10)
        answer.append(total)
        verifies += 1
    return pd.Series(answer, index=index), verifies


def positive_series(frame, key, *, positive_volume=False):
    values = frame.set_index("date")
    values.index = values.index.as_unit("ns")
    x = values[key]
    visible = x.gt(0) & np.isfinite(x)
    if positive_volume:
        visible &= values["volume"].gt(0) & np.isfinite(values["volume"])
    return x.where(visible)


def prepare(manifest):
    shard_plan = read(checked(manifest))
    reader = IndependentShardRead(manifest)
    raw_schedule = read(checked(shard_plan["schedule"]))
    start, stop = map(pd.Timestamp, (shard_plan["first_time"], shard_plan["stop_exclusive"]))
    dates = pd.date_range(start, stop - WEEK - DELAY, freq="7D").as_unit("ns")
    members = []
    for clock in dates:
        daily = raw_schedule["days"][clock.date().isoformat()]
        assert pd.Timestamp(daily["latest_input_close"]) < clock
        assert len(daily["pairs"]) == len(set(daily["pairs"])) == 80
        members.append(dict.fromkeys(daily["pairs"], True))
    active = pd.DataFrame(members, index=dates).sort_index(axis=1).eq(True)
    features = {key: {} for key in ("close", "trailing_high", "four_week_open", "year_open")}
    labels = {key: {} for key in ("gross", "funding")}
    evidence = {"eligible_contracts": len(active.columns), "raw_clocks": len(dates),
                "causal_prefix_checks": 0, "anchor_endpoint_checks": 0, "independent_funding_checks": 0}
    for pair in active:
        daily = positive_series(reader(pair, "1d-futures"), "close", positive_volume=True)
        assert daily.index.equals(daily.index.normalize())
        close_known = daily.shift(freq=DAY)
        raw = exposures(close_known, dates)
        evidence["anchor_endpoint_checks"] += verify_exposure(close_known, raw, dates)
        evidence["causal_prefix_checks"] += 1
        usable = active[pair] & raw.notna().all(axis=1)
        for name in features:
            features[name][pair] = raw[name].where(usable)
        if not usable.any():
            continue
        selected = dates[usable]
        quotes = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
        entry = quotes.reindex(selected + DELAY).set_axis(selected)
        exit_ = quotes.reindex(selected + WEEK + DELAY).set_axis(selected)
        labels["gross"][pair] = exit_.div(entry).sub(1)
        quote = positive_series(reader(pair, "1h-mark"), "open")
        cash, checks = funding_cash(reader(pair, "1h-funding_rate"), quote, selected)
        labels["funding"][pair] = cash.div(entry)
        evidence["independent_funding_checks"] += checks
    wide = {name: pd.DataFrame(rows, index=dates) for name, rows in features.items()}
    covered = wide["close"].count(axis=1).ge(40)
    evidence["clocks_with_40_markets"] = int(covered.sum())
    evidence["native_input_read_counts"] = dict(reader.calls)
    panels = {name: frame.loc[covered] for name, frame in wide.items()}
    targets = {name: pd.DataFrame(rows, index=dates).reindex(columns=active.columns).loc[covered]
               for name, rows in labels.items()}
    return panels, targets, evidence


def tail_stats(scores, gross, funding):
    rows = {name: {leg: [] for leg in SIDES} for name in scores}
    dates = []
    for clock, available in gross.iterrows():
        chosen = {}
        for name, factor in scores.items():
            row = factor.loc[clock].dropna()
            ranks = {"long": row.nlargest(TAIL_SIZE).index, "short": row.nsmallest(TAIL_SIZE).index}
            assert ranks["long"].intersection(ranks["short"]).empty
            chosen[name] = {
                leg: np.column_stack([available.loc[pairs], funding.loc[clock, pairs]])
                for leg, pairs in ranks.items()
            }
        if not all(len(x) == TAIL_SIZE and np.isfinite(x).all()
                   for legs in chosen.values() for x in legs.values()):
            continue
        dates.append(clock.isoformat())
        for name, legs in chosen.items():
            for leg, values in legs.items():
                rows[name][leg].extend(values)
    results = {}
    for cost in COSTS:
        fee = cost / 10000
        results[str(cost)] = {}
        for name, legs in rows.items():
            setup = {}
            for leg, points in legs.items():
                if not points:
                    setup[leg] = None
                    continue
                price, fund = np.asarray(points).T
                sign = SIDES[leg]
                net = (sign * (price - fund) - fee * (2 + price)) / (1 + fee)
                setup[leg] = {**summarize_tail(net.tolist()), "mean": float(net.mean()),
                              "mean_funding_contribution": float((-sign * fund / (1 + fee)).mean())}
            results[str(cost)][name] = setup
    return dates, results


def evaluate(root, scores, labels):
    root.mkdir()
    gross, funding = labels["gross"], labels["funding"]
    cash_path = root / "funding_to_open.csv.gz"
    funding.to_csv(cash_path, compression="gzip")
    phases, clarity = {}, {}
    for phase, values in (("gross", gross), ("with_funding", gross - funding)):
        sub = root / phase
        sub.mkdir()
        path = sub / "labels.csv.gz"
        values.to_csv(path, compression="gzip")
        native = {name: native_review(sub / name, panel, path) for name, panel in scores.items()}
        clarity[phase] = sum(native_checks(sub / name, path, run) for name, run in native.items())
        phases[phase] = native
    dates, economics = tail_stats(scores, gross, funding)
    return {"native": phases, "rank_ic_reconciliation_rows": clarity,
            "matched_economic_dates": dates, "by_cost_bp": economics}


def check(results):
    case = results["pooled"]
    pooled = case["native"]["with_funding"]
    shared = {
        "positive_pooled_qualified_ic": pooled[ANCHOR]["ic_mean"] > max(.03, *(pooled[n]["ic_mean"] for n in CONTROLS)),
        "positive_annual_ic": all(results[y]["native"]["with_funding"][ANCHOR]["ic_mean"] > 0 for y in YEARS),
        "matched_sample_minimum": all(len(results[y]["matched_economic_dates"]) >= 30 for y in YEARS),
    }
    sides = {}
    for side in SIDES:
        flags = {}
        for cost in map(str, COSTS):
            for year in YEARS:
                results_for_fee = results[year]["by_cost_bp"][cost]
                found = results_for_fee[ANCHOR][side]
                flags[f"{year}_{cost}bp_mean"] = bool(found) and found["mean"] > max(
                    0, *(results_for_fee[n][side]["mean"] for n in CONTROLS))
            pooled_fee = case["by_cost_bp"][cost]
            found = pooled_fee[ANCHOR][side]
            flags[f"all_{cost}bp_positive_tail"] = bool(found) and found["up_5pct"] > max(
                pooled_fee[n][side]["up_5pct"] for n in CONTROLS)
            flags[f"all_{cost}bp_negative_tail"] = bool(found) and found["down_5pct"] <= min(
                pooled_fee[n][side]["down_5pct"] for n in CONTROLS)
        sides[side] = {"passed": all(shared.values()) and all(flags.values()), "checks": flags}
    return {"shared": shared, "sides": sides, "advance": any(out["passed"] for out in sides.values())}


def main():
    gate_source = receipt(GATE)
    corpus = read(checked(gate_source))
    source = corpus["manifest"]
    assert corpus["checked_full_native_runner_and_sources"] and corpus["source_schedule_days"] == 1060
    core = [HERE / name for name in ("protocol.json", "source_notes.md", "source_review.json", "study.py")]
    core += [AGENT.parent / "pyproject.toml", HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md",
                                         "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    frozen = HERE / "freeze.json"
    manifest = {"files": [receipt(p) for p in core], "source_gate": gate_source, "market_manifest": source,
                "git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                "economics_observed_at_freeze": False}
    if frozen.exists():
        assert read(frozen) == manifest
    else:
        write(frozen, manifest)
    inputs, targets, evidence = prepare(source)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, inputs) for name in MODELS}
    assert all(frame.notna().equals(inputs["close"].notna()) for frame in scores.values())
    assert scores[ANCHOR].le(1).where(scores[ANCHOR].notna(), True).all(axis=None)
    folder = HERE / "diagnostics"
    folder.mkdir()
    index = inputs["close"].index
    windows = {
        **{year: index[index.year == int(year)] for year in YEARS}, "pooled": index,
        "later": index[index >= pd.Timestamp("2026-11-09", tz="UTC")],
    }
    by_window = {}
    for name, keep in windows.items():
        by_window[name] = evaluate(folder / name, {n: x.loc[keep] for n, x in scores.items()},
                                   {n: x.loc[keep] for n, x in targets.items()})
        print(name, "matched", len(by_window[name]["matched_economic_dates"]), flush=True)
    decision = check(by_window)
    write(HERE / "result.json", {"frozen": receipt(frozen), "evidence": evidence, "windows": by_window,
                                 "decision": decision, "native_factor_analysis_runs": 6 * len(windows),
                                 "new_native_accounts": 0, "orders_enabled": False})
    print("advance", decision["advance"], flush=True)


if __name__ == "__main__":
    main()
