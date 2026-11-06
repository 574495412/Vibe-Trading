"""Scalar feature checks, causal invariance and independent target selection."""

import importlib.util
import sys
import numpy as np
import pandas as pd
from freeze import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from src.factors.registry import Registry
from prepare import select


def main():
    p = read(HERE / "protocol.json")
    prep = read(HERE / "prepared.json")
    reg = Registry()
    counts = {}
    causal = 0
    for market, c in p["markets"].items():
        folder = HERE / "inputs" / market
        tr = pd.read_csv(folder / "total_return.csv", index_col=0, parse_dates=True)
        elig = pd.read_csv(folder / "eligible.csv", index_col=0, parse_dates=True)
        high = pd.read_csv(folder / "factors/HIGH.csv", index_col=0, parse_dates=True)
        mom = pd.read_csv(folder / "factors/MOM.csv", index_col=0, parse_dates=True)
        decisions = read(HERE / "inputs" / ("decisions.json" if market == "US" else "decisions_HK.json"))
        checked = 0
        for day in high.index:
            i = tr.index.get_loc(day)
            hs = {}
            ms = {}
            for s in tr.columns:
                if not elig.loc[day, s]:
                    continue
                xs = tr[s].iloc[i - 252 : i + 1].to_list()
                assert len(xs) == 253 and all(np.isfinite(x) and x > 0 for x in xs)
                hs[s] = xs[-1] / max(xs[1:])
                ms[s] = xs[-22] / xs[0] - 1
                assert abs(ms[s] - mom.loc[day, s]) < 1e-10
                checked += 1
            # zscore is monotone; compare full eligible ranking including ties.
            assert np.allclose(pd.Series(hs).rank().to_numpy(), high.loc[day, list(hs)].rank().to_numpy(), atol=1e-8)
            targets = select({"HIGH": hs, "MOM": ms}, c["n"], c["budget"])
            for name, w in targets.items():
                actual = decisions[str(day.date())]["allocations"][name]["weights"]
                assert {s[:-3]: v for s, v in w.items()} == actual, (market, day, name)
        # Last six months overwritten: earlier observations must be identical.
        cut = max(253, len(tr) - 126)
        changed = tr.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(2, 10, len(tr) - cut)[:, None]
        for frame in [tr, changed]:
            xs = {
                "HIGH": reg.compute("academic_high52w", {"close": frame}),
                "MOM": reg.compute(
                    "core_momentum_252_21", {"close": frame, "cash_dividend": frame * 0, "split_ratio": frame * 0 + 1}
                ),
            }
            if frame is tr:
                before = xs
            else:
                for k in xs:
                    pd.testing.assert_frame_equal(before[k].iloc[:cut], xs[k].iloc[:cut])
                    causal += 1
        # Target file uses all source stocks; an independently sliced past gives
        # the same earlier generated weights, no forward-return input involved.
        frames = {
            r["symbol"]: pd.read_csv(r["path"], index_col=0, parse_dates=True)
            for r in prep["prices"]
            if r["symbol"] in prep["markets"][market]["stock_symbols"]
        }
        spec = importlib.util.spec_from_file_location("signals_" + market, HERE / "signal_template.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.N = c["n"]
        mod.BUDGET = c["budget"]
        full = mod.SignalEngine().generate(frames)
        last = high.index[len(high) // 2]
        truncated = mod.SignalEngine().generate({s: f.loc[:last] for s, f in frames.items()})
        for s in full:
            pd.testing.assert_series_equal(full[s].loc[:last], truncated[s])
            causal += 1
        for day in high.index:
            expected = decisions[str(day.date())]["allocations"]["COMBO"]["weights"]
            for s in full:
                assert abs(full[s].loc[day] - expected.get(s[:-3], 0)) < 1e-10
        counts[market] = {
            "factor_cells_per_component": checked,
            "months": len(high),
            "min_eligible": int(elig.sum(axis=1).min()),
            "max_eligible": int(elig.sum(axis=1).max()),
        }
    save(
        HERE / "input_verification.json",
        {
            "counts": counts,
            "causal_invariance_checks": causal,
            "protocol_sha256": sha(HERE / "protocol.json"),
            "prepared_sha256": sha(HERE / "prepared.json"),
            "no_account_returns_used": True,
        },
    )
    print(counts, "causal checks", causal)


if __name__ == "__main__":
    main()
