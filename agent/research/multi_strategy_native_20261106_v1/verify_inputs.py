"""Scalar source-equation checks independent of the native allocation module."""

import math
import statistics
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha, module


def scalar_weights(nav, day, mode):
    past = nav.loc[:day]
    names = list(past)
    months = list(past.groupby(past.index.to_period("M")).tail(1).index)

    def ranks(v):
        return {s: sum(x < v[s] for x in v.values()) + (sum(x == v[s] for x in v.values()) + 1) / 2 for s in names}

    m6 = {s: past.loc[day, s] / past.loc[months[-7], s] - 1 for s in names}
    m4 = {s: past.loc[day, s] / past.loc[months[-5], s] - 1 for s in names}
    raw = {s: [b / a - 1 for a, b in zip(past[s].tolist(), past[s].tolist()[1:])] for s in names}
    v60 = {s: statistics.stdev(raw[s][-60:]) for s in names}
    out = {s: 0.0 for s in names}
    if mode == "EQ":
        return {s: 1 / len(names) for s in names}
    if mode in ["IV60", "MOM6", "AAA"]:
        chosen = names if mode == "IV60" else sorted(names, key=lambda s: (-m6[s], s))[:2]
        if mode == "MOM6":
            return {s: 1 / 2 if s in chosen else 0 for s in names}
        if any(v60[s] <= 0 for s in chosen):
            raise ValueError("undefinedinversevol")
        inv = {s: 1 / v60[s] for s in chosen}
        return {s: inv.get(s, 0) / sum(inv.values()) for s in names}
    start = past.index.get_loc(months[-5]) - 1
    windows = {s: raw[s][start:] for s in names}
    vol = {s: statistics.stdev(windows[s]) for s in names}

    def correlation(a, b):
        x = [v - statistics.mean(a) for v in a]
        y = [v - statistics.mean(b) for v in b]
        return sum(v * w for v, w in zip(x, y)) / math.sqrt(sum(v * v for v in x) * sum(w * w for w in y))

    cr = {s: sum(correlation(windows[s], windows[t]) for t in names) for s in names}
    mr, vr, rr = ranks(m4), ranks({s: -vol[s] for s in names}), ranks({s: -cr[s] for s in names})
    score = {s: mr[s] + 0.5 * vr[s] + 0.5 * rr[s] for s in names}
    cut = sorted(score.values(), reverse=True)[1]
    chosen = [s for s in names if score[s] >= cut and m4[s] >= 0]
    if chosen:
        for s in chosen:
            out[s] = min(1 / len(chosen), 0.5)
    return out


def expected_targets(candidate, inputs, calendar=None):
    mode = candidate["mode"]
    anchor = max(inputs.values(), key=len)
    idx = anchor.index
    if mode.startswith("SLEEVE_"):
        k = int(mode[-1])
        return {s: f[f"sleeve_{k}"] for s, f in inputs.items()}
    nav = pd.DataFrame({f"S{k}": anchor[f"nav_{k}"] for k in range(3)})
    w = pd.DataFrame(index=idx[anchor.allocation_decision.eq(1)], columns=nav.columns, dtype=float)
    for day in w.index:
        w.loc[day] = pd.Series(scalar_weights(nav, day, mode))
    w = w.reindex(idx).ffill().fillna(0)
    return {s: sum(w[f"S{k}"].reindex(f.index) * f[f"sleeve_{k}"] for k in range(3)) for s, f in inputs.items()}


def main():
    p = read(HERE / "protocol.json")
    prep = read(HERE / "prepared.json")
    log = read(HERE / "inputs/allocation_weights.json")
    checks = 0
    targetchecks = 0
    errors = {}
    signal = module("native_allocation_template", HERE / "signal_template.py")
    for market, c in p["markets"].items():
        nav = pd.read_csv(HERE / "inputs" / market / "reference_nav.csv", index_col=0, parse_dates=True)
        decisions = read(HERE / "inputs" / ("decisions.json" if market == "US" else "decisions_HK.json"))
        frames = {
            r["symbol"]: pd.read_csv(r["path"], index_col=0, parse_dates=True)
            for r in prep["prices"]
            if r["symbol"] in prep["markets"][market]["all_symbols"]
        }
        for mode in ["EQ", "IV60", "MOM6", "AAA", "FAA"]:
            if mode in prep["input_errors"][market]:
                signal.MODE = mode
                try:
                    signal.SignalEngine().generate(frames)
                except ValueError as exc:
                    errors[market + "_" + mode] = str(exc)
                else:
                    raise AssertionError("Expected native failure")
                continue
            for day, record in log[market].items():
                expected = scalar_weights(nav, pd.Timestamp(day), mode)
                for s, v in expected.items():
                    assert abs(record[mode][s] - v) < 1e-10, (market, day, mode, s)
                    checks += 1
            signal.MODE = mode
            actual = signal.SignalEngine().generate(frames)
            expected = expected_targets({"mode": mode}, frames)
            for s in actual:
                assert np.allclose(actual[s], expected[s], atol=1e-10)
                targetchecks += len(actual[s])
            for day, d in decisions.items():
                for s, f in actual.items():
                    assert abs(f.loc[day] - d["allocations"][mode]["weights"].get(s[:-3], 0)) < 1e-10
        # Verify exactly the declared6monthwarmup boundary, no return-basedcut.
        first = pd.Timestamp(prep["markets"][market]["dates"][0])
        assert len(nav.loc[:first].groupby(nav.loc[:first].index.to_period("M")).tail(1)) == 7
    save(
        HERE / "input_verification.json",
        {
            "scalar_weight_cells": checks,
            "daily_native_target_cells": targetchecks,
            "undefined_inputs_preserved": errors,
            "prepared_sha256": sha(HERE / "prepared.json"),
            "allocator_sha256": sha(ROOT / "agent/src/quantlib/strategy_allocation.py"),
            "no_new_account_returns_used": True,
        },
    )
    print("weight checks", checks, "target checks", targetchecks, "undefined", errors)


if __name__ == "__main__":
    main()
