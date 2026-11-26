"""Run native factor diagnostics on the pinned Binance near/deep depth panel."""

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from capture import END_LAG, FIVE_MIN, HERE, LOOKBACK, PROTOCOL, cohorts
from crypto_panic_rebound_20261126_v1.study import (
    Registry, checked, loaded_bars, native_review, read, receipt, write,
)


NAMES = tuple(f"core_depth_{label}" for label in ("gradient", "near", "return"))
HORIZONS = {4: pd.Timedelta(hours=4), 24: pd.Timedelta(days=1)}


def collect(frozen, input_record, rule):
    out = {year: [] for year in frozen["plans"]}
    statuses = {year: Counter() for year in out}
    for day, tasks in cohorts(frozen, rule):
        year = str(day.year)
        archive = read(checked(input_record["days"][day.date().isoformat()]))
        assert pd.Timestamp(archive["day"]) == day
        assert [row["pair"] for row in archive["rows"]] == [pair for _, pair, _ in tasks]
        for row in archive["rows"]:
            statuses[year][row["status"]] += 1
            if row["status"] != "ok":
                continue
            for observation in row["points"]:
                clock, source = map(pd.Timestamp, (observation["time"], observation["latest_source"]))
                assert clock.normalize() == day and clock.hour in rule["decision_hours_utc"]
                assert clock - LOOKBACK <= source <= clock - END_LAG
                assert observation["snapshots"] >= 36
                assert all(-1 <= observation[k] <= 1 for k in ("near", "deep"))
                out[year].append({"time": clock, "pair": row["pair"],
                                  "near": observation["near"], "deep": observation["deep"]})
    return out, statuses


def prepare(plan, points, rule):
    tape = pd.DataFrame(points).set_index(["time", "pair"]).sort_index()
    assert tape.index.is_unique
    near, deep = (tape[key].unstack() for key in ("near", "deep"))
    clocks = near.index
    fingerprints = read(checked(plan["data_receipts"]))
    close, momentum, labels = {}, {}, {key: {} for key in HORIZONS}
    for pair in near.columns:
        traded_close = loaded_bars(plan, fingerprints, pair, "5m", "close")
        past = traded_close.reindex(clocks - LOOKBACK - FIVE_MIN).set_axis(clocks)
        current = traded_close.reindex(clocks - FIVE_MIN).set_axis(clocks)
        close[pair] = current
        momentum[pair] = np.log(current.div(past))
        traded_open = loaded_bars(plan, fingerprints, pair, "5m", "open")
        entry = traded_open.reindex(clocks + FIVE_MIN).set_axis(clocks)
        for key, delay in HORIZONS.items():
            exit_ = traded_open.reindex(clocks + FIVE_MIN + delay).set_axis(clocks)
            labels[key][pair] = exit_.div(entry).sub(1)
    prices, prices_move = (pd.DataFrame(x, index=clocks) for x in (close, momentum))
    common = near.notna() & deep.notna() & prices_move.notna() & prices.notna()
    passed = common.sum(axis=1).ge(rule["minimum_observed_alts"])
    inputs = {key: values.where(common).loc[passed] for key, values in {
        "close": prices, "momentum": prices_move, "near": near, "deep": deep,
    }.items()}
    target = {h: pd.DataFrame(x, index=clocks).where(common).loc[passed] for h, x in labels.items()}
    return inputs, target


def payoff(scores, target):
    paths = {name: [] for name in scores}
    matched = []
    for clock, quotes in target.iterrows():
        selected = {name: quotes.reindex(frame.loc[clock].nlargest(4).index).to_numpy()
                    for name, frame in scores.items()}
        if not all(len(picked) == 4 and np.isfinite(picked).all() for picked in selected.values()):
            continue
        matched.append(clock.isoformat())
        for name, picked in selected.items():
            paths[name].extend(picked)
    outcomes = {}
    for cost in (8, 15):
        fee = cost / 10000
        for name, raw in paths.items():
            gain = (1 + np.asarray(raw)) * (1 - fee) / (1 + fee) - 1
            outcomes.setdefault(str(cost), {})[name] = ({
                "n": len(gain), "mean": float(gain.mean()), "up_5pct": float((gain >= .05).mean()),
                "down_5pct": float((gain <= -.05).mean()),
            } if len(gain) else {"n": 0})
    return {"matched": matched, "by_cost": outcomes}


def evaluate(native, tails, years):
    candidate, *controls = NAMES
    key = native["full"][candidate]
    checks = {"native_ok": all(row["status"] == "ok" for table in native.values() for row in table.values()),
              "pooled_ic": key["ic_mean"] > max(.02, *(native["full"][x]["ic_mean"] for x in controls)),
              "pooled_ir": key["ir"] > .15}
    for year in years:
        checks[f"{year}_count"] = len(tails[year]["matched"]) >= 80
        checks[f"{year}_ic"] = native[year][candidate]["ic_mean"] > 0
        for cost, stats in tails[year]["by_cost"].items():
            active = stats[candidate]
            checks[f"{year}_{cost}bp"] = active["n"] > 0 and (
                active["mean"] > max(0, *(stats[c]["mean"] for c in controls))
                and active["up_5pct"] > max(stats[c]["up_5pct"] for c in controls)
                and active["down_5pct"] <= max(stats[c]["down_5pct"] for c in controls)
            )
    return checks


def main():
    source = read(HERE / "inputs.json")
    frozen = read(checked(source["freeze"]))
    for ref in frozen["source_files"]:
        checked(ref)
    rule = read(PROTOCOL)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(NAMES) and not registry.health()["failed"], registry.health()
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    points, coverage = collect(frozen, source, rule)
    prepared = {}
    for year, plan in frozen["plans"].items():
        panel, bounds = prepare(read(checked(plan)), points[year], rule)
        scores = {name: registry.compute(name, panel) for name in NAMES}
        assert all(score.notna().equals(panel["close"].notna()) for score in scores.values())
        prepared[year] = scores, bounds
    report = {}
    for h in HORIZONS:
        groups = {}
        for year, (scores, bounds) in prepared.items():
            target = bounds[h]
            if h == 24:
                target = target.loc[target.index.hour == 12]
            groups[year] = {name: x.loc[target.index] for name, x in scores.items()}, target
        groups["full"] = (
            {name: pd.concat([scores[name] for scores, _ in groups.values()]).sort_index(axis=1)
             for name in NAMES},
            pd.concat([target for _, target in groups.values()]).sort_index(axis=1),
        )
        results, tails = {}, {}
        for label, (scores, target) in groups.items():
            dest = output / f"{h}h" / label
            dest.mkdir(parents=True)
            prices = dest / "labels.csv.gz"
            target.to_csv(prices, compression="gzip")
            results[label] = {name: native_review(dest / name, values, prices)
                              for name, values in scores.items()}
            tails[label] = payoff(scores, target)
        report[f"{h}h"] = {"native": results, "payoff": tails}
    primary = report["4h"]
    gates = evaluate(primary["native"], primary["payoff"], frozen["plans"])
    write(HERE / "result.json", {"source": receipt(HERE / "inputs.json"), "archive_status": coverage,
                                 "horizons": report, "primary_gates": gates, "advance": all(gates.values()),
                                 "native_factor_analysis_runs": 18, "funded_accounts": 0})
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
