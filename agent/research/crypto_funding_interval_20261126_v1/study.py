"""Screen causal funding-cadence shocks on the archived perpetual universe."""

from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_extreme_bar_skew_20261126_v1.study import funded_cash
from crypto_signed_semivariance_20261126_v1.study import native_checks
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, IndependentShardRead, positive_series,
)
from perp_discount_reversal_20261126_v1.study import (
    AGENT, FT, Registry, checked, native_review, read, receipt, summarize_tail, write,
)


EFFECTIVE = pd.Timestamp("2025-05-02T08:00:00Z")
YEARS = ("2025", "2026")
SIDES = {"long": 1, "short": -1}
CANDIDATE = "core_crypto_funding_cadence_shock"
CONTROLS = ("core_crypto_funding_cadence_level", "core_crypto_funding_cadence_price")
MODELS = (CANDIDATE, *CONTROLS)
FIELDS = ("close", "prior_close", "cadence_pressure", "funding_per_hour")


def cadence(events, clocks):
    rates = events.set_index("date").funding_rate
    rates.index = rates.index.as_unit("ns")
    assert rates.index.is_unique and rates.index.is_monotonic_increasing and rates.index.equals(rates.index.floor("h"))
    assert np.isfinite(rates).all()
    hours = rates.index.to_series().diff() / pd.Timedelta(hours=1)
    pre = hours.shift(2)
    stable = pre.isin((4, 8)) & pre.eq(hours.shift(3)) & pre.eq(hours.shift(4))
    same_sign = (rates * rates.shift() > 0)
    switch = stable & hours.eq(1) & hours.shift().eq(1) & same_sign & (rates.index >= EFFECTIVE)
    latest_mean = ((rates + rates.shift()) / 2).loc[switch]
    lookup = clocks - DELAY
    event_score = latest_mean.reindex(lookup, method="ffill", tolerance=DAY - DELAY).fillna(0).set_axis(clocks)
    level = rates.div(hours.where(hours.between(1, 8))).reindex(
        lookup, method="ffill", tolerance=pd.Timedelta(hours=8),
    ).set_axis(clocks)
    return pd.DataFrame({"cadence_pressure": event_score, "funding_per_hour": level}), latest_mean


def verify_cadence(events, clocks, values, switches):
    prior = clocks[:len(clocks) // 2]
    prefix = events.loc[events.date < prior[-1]]
    pd.testing.assert_frame_equal(cadence(prefix, prior)[0], values.loc[prior], check_exact=True)
    rates = events.set_index("date").funding_rate
    for date, value in switches.items():
        idx = rates.index.get_loc(date)
        chain = rates.iloc[idx - 5: idx + 1]
        a, b, c, d, e = (right - left for left, right in zip(chain.index, chain.index[1:]))
        assert a == b == c and a in (pd.Timedelta(hours=4), pd.Timedelta(hours=8))
        assert d == e == pd.Timedelta(hours=1)
        assert (chain.iloc[-2] + chain.iloc[-1]) / 2 == value and chain.iloc[-2] * chain.iloc[-1] > 0
    return len(switches)


def prepare(manifest):
    plan = read(checked(manifest))
    schedule = read(checked(plan["schedule"]))["days"]
    stop = pd.Timestamp(plan["stop_exclusive"])
    clocks = pd.date_range(EFFECTIVE.ceil("D") + DELAY, stop - DAY - 2 * DELAY, freq="D").as_unit("ns")
    clocks = clocks[clocks.year == (clocks + DAY + DELAY).year]
    rows = [schedule[clock.date().isoformat()] for clock in clocks]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < clock
               for row, clock in zip(rows, clocks, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in rows], index=clocks).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest)
    fields = {name: {} for name in FIELDS}
    labels = {name: {} for name in ("gross", "funding")}
    source_events = {}
    settlements = 0
    for pair in active:
        raw_events = reader(pair, "1h-funding_rate")
        state, changes = cadence(raw_events, clocks)
        assert verify_cadence(raw_events, clocks, state, changes) == len(changes)
        if len(changes):
            source_events[pair] = {clock.isoformat(): value for clock, value in changes.items()}
        raw_prices = reader(pair, "5m-futures")
        close = positive_series(raw_prices, "close", positive_volume=True)
        state["close"] = close.reindex(clocks - DELAY).set_axis(clocks)
        state["prior_close"] = close.reindex(clocks - DAY - DELAY).set_axis(clocks)
        valid = active[pair] & state.notna().all(axis=1)
        for name in FIELDS:
            fields[name][pair] = state[name].where(valid)
        if not valid.any():
            continue
        prices = positive_series(raw_prices, "open", positive_volume=True)
        selected = clocks[valid]
        entry = prices.reindex(selected + DELAY).set_axis(selected)
        exit_ = prices.reindex(selected + DAY + DELAY).set_axis(selected)
        marks = positive_series(reader(pair, "1h-mark"), "open")
        cash, count = funded_cash(raw_events, marks, selected)
        settlements += count
        labels["gross"][pair] = exit_.div(entry).sub(1)
        labels["funding"][pair] = cash.div(entry)
    panels = {name: pd.DataFrame(reports, index=clocks) for name, reports in fields.items()}
    present = (panels["close"].count(axis=1) >= 40) & (panels["cadence_pressure"].fillna(0) != 0).any(axis=1)
    target = {name: pd.DataFrame(reports, index=clocks).reindex(columns=active.columns).loc[present]
              for name, reports in labels.items()}
    return {name: table.loc[present] for name, table in panels.items()}, target, {
        "clock_count": len(clocks), "active_event_clocks": int(present.sum()),
        "prefix_checks": len(active.columns), "funding_label_checks": settlements,
        "source_switches": source_events, "reads": dict(reader.calls),
    }


def opportunity_economics(scores, target):
    matched = {side: [] for side in SIDES}
    outcomes = {side: {name: [] for name in MODELS} for side in SIDES}
    for clock, candidate in scores[CANDIDATE].iterrows():
        for side, sign in SIDES.items():
            signal = candidate.index[sign * candidate > 0]
            count = len(signal)
            if not count:
                continue
            picks = {CANDIDATE: signal}
            for name in CONTROLS:
                values = sign * scores[name].loc[clock].dropna()
                picks[name] = values.nlargest(count, keep="first").index
            priced = {name: np.column_stack([target[field].loc[clock, pairs] for field in ("gross", "funding")])
                      for name, pairs in picks.items()}
            if not all(len(rows) == count and np.isfinite(rows).all() for rows in priced.values()):
                continue
            matched[side].append({"clock": clock.isoformat(), "selections": {name: list(pairs) for name, pairs in picks.items()}})
            for name, rows in priced.items():
                outcomes[side][name].extend(rows)
    economics = {}
    for cost in COSTS:
        fee = cost / 10_000
        cases = {}
        for side, sign in SIDES.items():
            cases[side] = {}
            for name, rows in outcomes[side].items():
                if not rows:
                    cases[side][name] = None
                    continue
                gross, funding = np.asarray(rows).T
                net = (sign * (gross - funding) - fee * (2 + gross)) / (1 + fee)
                cases[side][name] = {"mean": float(net.mean()), **summarize_tail(net.tolist())}
        economics[str(cost)] = cases
    return matched, economics


def evaluate(root, scores, target):
    root.mkdir()
    earned = target["gross"] - target["funding"]
    target["funding"].to_csv(root / "funding.csv.gz", compression="gzip")
    results, verified_rows = {}, 0
    for name, labels in (("gross", target["gross"]), ("funded", earned)):
        directory = root / name
        directory.mkdir()
        path = directory / "labels.csv.gz"
        labels.to_csv(path, compression="gzip")
        results[name] = {}
        for model, values in scores.items():
            metrics = native_review(directory / model, values, path)
            verified_rows += native_checks(directory / model, path, metrics)
            results[name][model] = metrics
    dates, economics = opportunity_economics(scores, target)
    return {"native": results, "verified_rank_ic_rows": verified_rows, "matched": dates, "economics": economics}


def admission(sections):
    if any(year not in sections for year in YEARS):
        return {side: {"advance": False, "missing_year_evidence": True} for side in SIDES}
    total = sections["pooled"]["native"]["funded"]
    shared = {
        "pooled_rank_ic": total[CANDIDATE]["ic_mean"] > max(.03, *(total[name]["ic_mean"] for name in CONTROLS)),
        "annual_rank_ic": all(sections[y]["native"]["funded"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
    }
    checks = {}
    for side in SIDES:
        flags = {**shared, "event_day_support": all(len(sections[y]["matched"][side]) >= 10 for y in YEARS)}
        for bps in map(str, COSTS):
            values = sections["pooled"]["economics"][bps][side]
            candidate = values[CANDIDATE]
            flags[f"tails_{bps}bp"] = bool(candidate) and all(
                candidate["up_5pct"] > values[name]["up_5pct"] and candidate["down_5pct"] <= values[name]["down_5pct"]
                for name in CONTROLS
            )
            for year in YEARS:
                values = sections[year]["economics"][bps][side]
                candidate = values[CANDIDATE]
                flags[f"{year}_mean_{bps}bp"] = bool(candidate) and candidate["mean"] > max(
                    0, *(values[name]["mean"] for name in CONTROLS),
                )
        checks[side] = {"advance": all(flags.values()), "checks": flags}
    return checks


def main():
    gate = receipt(GATE)
    validated = read(checked(gate))
    assert validated["checked_full_native_runner_and_sources"]
    files = [HERE / "protocol.json", Path(__file__), AGENT.parent / "pyproject.toml",
             *(HERE.parent / name / "study.py" for name in ("crypto_extreme_bar_skew_20261126_v1",
                 "crypto_weekly_high_anchor_20261126_v1", "crypto_signed_semivariance_20261126_v1",
                 "perp_discount_reversal_20261126_v1")),
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / file for file in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    path = HERE / "freeze.json"
    frozen = {"files": [receipt(file) for file in files], "market_gate": gate, "manifest": validated["manifest"],
              "source_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
              "economics_observed_at_freeze": False}
    if path.exists():
        assert read(path) == frozen
    else:
        write(path, frozen)
    panel, target, coverage = prepare(validated["manifest"])
    sections = {}
    if len(panel["close"]):
        registry = Registry(zoo_root=HERE / "zoo")
        assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
        scores = {name: registry.compute(name, panel) for name in MODELS}
        assert all(frame.notna().equals(scores[CANDIDATE].notna()) for frame in scores.values())
        output = HERE / "diagnostics"
        output.mkdir()
        clocks = panel["close"].index
        for year in (*YEARS, "pooled"):
            selected = clocks if year == "pooled" else clocks[clocks.year == int(year)]
            if len(selected):
                sections[year] = evaluate(output / year, {name: rows.loc[selected] for name, rows in scores.items()},
                                          {name: rows.loc[selected] for name, rows in target.items()})
                print(year, {side: len(events) for side, events in sections[year]["matched"].items()}, flush=True)
    verdict = admission(sections)
    write(HERE / "result.json", {"frozen": receipt(path), "coverage": coverage, "sections": sections,
                                 "admission": verdict, "funded_accounts": 0, "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
