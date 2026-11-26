"""Screen the source-defined momentum and illiquidity intersections."""

from math import floor
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, IndependentShardRead, WEEK, YEARS, funding_cash, native_checks,
    positive_series,
)
from perp_discount_reversal_20261126_v1.study import (
    AGENT, FT, Registry, checked, native_review, read, receipt, summarize_tail, write,
)


HOLD = 14 * DAY
LOOKBACK = 14
CANDIDATES = ("liquid_winner", "illiquid_loser")
CONTROLS = dict(zip(CANDIDATES, ("winner_control", "loser_control"), strict=True))
FIELDS = (*CANDIDATES, *CONTROLS.values())
IDS = {name: f"core_momentum_liquidity_{name}" for name in FIELDS}


def daily_archives(manifest):
    research = GATE.parent
    historic = FT / "research/crypto/nfi80_historical_universe_20261109/v003/flatboost-plan.json"
    refs = [read(research / f"annual_{name}.json")["contract"]["historical_schedule"]
            for name in ("2024_verified_progress", "matched_comparison")]
    refs += [read(historic)["historical_schedule"], read(checked(manifest["later_plan"]))["historical_schedule"]]
    first = (pd.Timestamp("2023-01-01", tz="UTC"), *map(pd.Timestamp, (
        "2025-01-01T00:00Z", "2026-01-01T00:00Z", "2026-11-10T00:00Z", manifest["stop_exclusive"],
    )))
    return refs, [(read(checked(ref))["daily_sources"], a, b)
                  for ref, a, b in zip(refs, first[:-1], first[1:], strict=True)]


def quote_history(pair, schedule_sources):
    retained = []
    for records, start, stop in schedule_sources:
        if pair not in records:
            continue
        source = records[pair]
        raw = read(checked(source.get("source", source)))
        dates = pd.DatetimeIndex(pd.to_datetime([int(row[0]) for row in raw], unit="ms", utc=True)).as_unit("ns") + DAY
        assert dates.equals(dates.normalize()) and dates.is_unique and dates.is_monotonic_increasing
        assert all(int(row[6]) == int(row[0]) + 86_400_000 - 1 for row in raw)
        table = pd.DataFrame([(float(row[4]), float(row[7])) for row in raw], index=dates, columns=["close", "quote"])
        retained.append(table.loc[(dates > start) & (dates <= stop)])
    merged = pd.concat(retained)
    assert merged.index.is_unique and merged.index.is_monotonic_increasing
    return merged.where(merged.gt(0) & np.isfinite(merged))


def exposures(data, dates):
    daily = data.reindex(pd.date_range(dates[0] - 26 * WEEK, dates[-1], freq="D"))
    price = daily["close"]
    price_return = price.pct_change(fill_method=None)
    impact = price_return.abs().div(daily["quote"]).rolling(LOOKBACK).mean()
    momentum = price.pct_change(LOOKBACK, fill_method=None)
    result = pd.DataFrame({"close": price, "momentum": momentum, "impact": impact}).reindex(dates)
    first = price.first_valid_index()
    if first is not None:
        result.loc[dates < first + 26 * WEEK] = np.nan
    return result


def groups(momentum, impact):
    size = floor(.30 * len(momentum))
    assert size >= 12
    def bins(values, low_name, high_name):
        # Allocate lows first if all observations tie. All other ranks use
        # lexical ties within the symbols that remain available.
        low_order = values.sort_values(kind="stable").index
        low = low_order[:size]
        high = values.drop(index=low).sort_values(ascending=False, kind="stable").index[:size]
        return {low_name: low, "neutral": low_order.difference(low.union(high)), high_name: high}

    momentum_bins = bins(momentum, "loser", "winner")
    liquidity_bins = bins(impact, "liquid", "illiquid")
    cells = {f"{liq}_{mom}": pairs.intersection(liquidity_bins[liq])
             for mom, pairs in momentum_bins.items() for liq in liquidity_bins}
    assert sum(map(len, cells.values())) == len(momentum)
    return momentum_bins, cells


def prepare(manifest_ref):
    manifest = read(checked(manifest_ref))
    schedule = read(checked(manifest["schedule"]))
    _, archives = daily_archives(manifest)
    start, stop = map(pd.Timestamp, (manifest["first_time"], manifest["stop_exclusive"]))
    clocks = pd.date_range(start, stop - HOLD - DELAY, freq="14D").as_unit("ns")
    windows = [schedule["days"][t.date().isoformat()] for t in clocks]
    for t, universe in zip(clocks, windows, strict=True):
        assert pd.Timestamp(universe["latest_input_close"]) < t and len(set(universe["pairs"])) == 80
    membership = pd.DataFrame([dict.fromkeys(w["pairs"], True) for w in windows], index=clocks).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest_ref)
    fields = {name: {} for name in ("close", "momentum", "impact", "gross", "funding")}
    checked_funding = checked_turnover = 0
    midpoint = clocks[len(clocks) // 2]
    for pair in membership:
        raw = quote_history(pair, archives)
        active = clocks[membership[pair]]
        for clock in active:
            expected = schedule["days"][clock.date().isoformat()]["ranked_quote_volume"][pair]
            assert np.isclose(raw.at[clock, "quote"], expected, rtol=1e-14, atol=0)
        checked_turnover += len(active)
        panel = exposures(raw, clocks)
        pd.testing.assert_frame_equal(exposures(raw.loc[:midpoint], clocks[clocks <= midpoint]),
                                      panel.loc[:midpoint], check_exact=True)
        valid = active[panel.loc[active].notna().all(axis=1)]
        close = positive_series(reader(pair, "1d-futures"), "close", positive_volume=True).shift(freq=DAY)
        np.testing.assert_allclose(close.reindex(valid), panel.loc[valid, "close"], rtol=1e-14, atol=0)
        for name in ("close", "momentum", "impact"):
            fields[name][pair] = panel.loc[valid, name]
        if not len(valid):
            continue
        traded = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
        entry = traded.reindex(valid + DELAY).set_axis(valid)
        exit_ = traded.reindex(valid + HOLD + DELAY).set_axis(valid)
        fields["gross"][pair] = exit_.div(entry).sub(1)
        rates = reader(pair, "1h-funding_rate")
        marks = positive_series(reader(pair, "1h-mark"), "open")
        first, checks_first = funding_cash(rates, marks, valid)
        second, checks_second = funding_cash(rates, marks, valid + WEEK)
        fields["funding"][pair] = (first + second.set_axis(valid)).div(entry)
        checked_funding += checks_first + checks_second
    data = {key: pd.DataFrame(values, index=clocks).reindex(columns=membership.columns) for key, values in fields.items()}
    ready = data["close"].count(axis=1).ge(40)
    return {name: table.loc[ready] for name, table in data.items()}, {
        "scheduled_clocks": len(clocks), "eligible_clocks": int(ready.sum()),
        "independent_input_reads": dict(reader.calls), "exact_pool_turnover_matches": checked_turnover,
        "causal_prefix_checks": len(membership.columns), "utc_settlement_week_checks": checked_funding,
    }


def signals(data):
    panel = {name: data["close"].copy() * np.nan for name in FIELDS}
    by_date = {}
    for clock, row in data["momentum"].iterrows():
        momentum = row.dropna()
        impact = data["impact"].loc[clock, momentum.index]
        assert impact.notna().all()
        bins, cells = groups(momentum, impact)
        winners, losers = bins["winner"], bins["loser"]
        panel["liquid_winner"].loc[clock, winners] = -impact.loc[winners]
        panel["winner_control"].loc[clock, winners] = momentum.loc[winners]
        panel["illiquid_loser"].loc[clock, losers] = impact.loc[losers]
        panel["loser_control"].loc[clock, losers] = -momentum.loc[losers]
        by_date[clock] = cells
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(IDS.values()) and not registry.health()["failed"]
    scores = {name: registry.compute(fid, {"close": data["close"], **panel}) for name, fid in IDS.items()}
    return scores, by_date


def evaluate(folder, data, scores, cells):
    gross, funding = (data[name] for name in ("gross", "funding"))
    folder.mkdir()
    funding.to_csv(folder / "funding.csv.gz", compression="gzip")
    native = {}
    for phase, labels in (("gross", gross), ("with_funding", gross - funding)):
        labels_path = folder / phase / "labels.csv.gz"
        labels_path.parent.mkdir()
        labels.to_csv(labels_path, compression="gzip")
        native[phase] = {}
        for name, factor in scores.items():
            diagnosis = labels_path.parent / name
            result = native_review(diagnosis, factor, labels_path)
            native[phase][name] = {**result, "independently_checked_ic_rows": native_checks(diagnosis, labels_path, result)}
    choices, observations = {}, {str(bp): {field: [] for field in FIELDS} for bp in COSTS}
    for date in gross.index:
        ranked = {name: cells[date][name] for name in CANDIDATES}
        assert all(scores[name].loc[date, pairs].notna().all() for name, pairs in ranked.items())
        ranked.update({control: scores[control].loc[date].nlargest(len(ranked[name])).index
                       for name, control in CONTROLS.items()})
        if any(len(pairs) < 3 or gross.loc[date, pairs].isna().any() or funding.loc[date, pairs].isna().any()
               for pairs in ranked.values()):
            continue
        choices[date.isoformat()] = {name: pairs.tolist() for name, pairs in ranked.items()}
        for bp in COSTS:
            fee = bp / 10000
            for name, pairs in ranked.items():
                price = gross.loc[date, pairs]
                net = (price - funding.loc[date, pairs] - fee * (2 + price)) / (1 + fee)
                observations[str(bp)][name].append(net.tolist())
    economics = {fee: {name: {**summarize_tail([value for row in rows for value in row]),
                               "equal_clock_mean": float(np.mean([np.mean(row) for row in rows]))}
                       for name, rows in options.items()} for fee, options in observations.items()}
    write(folder / "source_sort_membership.json", {date.isoformat(): {n: p.tolist() for n, p in cells[date].items()}
                                                   for date in gross.index})
    write(folder / "matching_selections.json", choices)
    return {"native": native, "by_cost_bp": economics, "matched_clocks": list(choices)}


def gate(results, name, control):
    pooled = results["pooled"]
    ic = pooled["native"]["with_funding"]
    checks = {"pooled_ic": ic[name]["ic_mean"] > max(.03, ic[control]["ic_mean"]),
              "annual_ic": all(results[year]["native"]["with_funding"][name]["ic_mean"] > 0 for year in YEARS),
              "annual_coverage": all(len(results[year]["matched_clocks"]) >= 18 for year in YEARS)}
    for cost in map(str, COSTS):
        a, b = (pooled["by_cost_bp"][cost][key] for key in (name, control))
        checks[f"pooled_tail_{cost}bp"] = a["up_5pct"] > b["up_5pct"] and a["down_5pct"] <= b["down_5pct"]
        for year in YEARS:
            annual = results[year]["by_cost_bp"][cost]
            checks[f"mean_{year}_{cost}bp"] = annual[name]["equal_clock_mean"] > max(0, annual[control]["equal_clock_mean"])
    return {"advance": all(checks.values()), "checks": checks}


def main():
    source = receipt(GATE)
    metadata = read(checked(source))
    assert metadata["checked_full_native_runner_and_sources"] and metadata["source_schedule_days"] == 1060
    market = metadata["manifest"]
    refs, _ = daily_archives(read(checked(market)))
    governed = [Path(__file__), *(HERE / k for k in ("protocol.json", "source_review.json", "source.pdf")),
                AGENT.parent / "pyproject.toml", HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
                HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
                HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
                *(AGENT / item for item in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                            "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py",
                                            "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md")),
                *sorted((HERE / "zoo/core").glob("*.py"))]
    freeze = HERE / "freeze.json"
    record = {"files": [receipt(path) for path in governed], "source_gate": source, "manifest": market,
              "daily_schedule_receipts": refs, "vibe_git_head": check_output(
                  ["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(), "economics_observed_at_freeze": False}
    if freeze.exists():
        assert read(freeze) == record
    else:
        write(freeze, record)
    data, evidence = prepare(market)
    scores, cells = signals(data)
    root = HERE / "diagnostics"
    root.mkdir()
    results = {}
    clocks = data["close"].index
    for year in (*YEARS, "pooled"):
        keep = clocks if year == "pooled" else clocks[clocks.year == int(year)]
        results[year] = evaluate(root / year, {key: frame.loc[keep] for key, frame in data.items()},
                                 {key: frame.loc[keep] for key, frame in scores.items()}, cells)
        print(year, len(results[year]["matched_clocks"]), flush=True)
    decisions = {name: gate(results, name, control) for name, control in CONTROLS.items()}
    write(HERE / "result.json", {"freeze": receipt(freeze), "coverage": evidence, "outcomes": results,
                                 "decisions": decisions, "native_factor_analysis_runs": 32,
                                 "funded_accounts": 0, "orders_enabled": False})
    print(decisions, flush=True)


if __name__ == "__main__":
    main()
