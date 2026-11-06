"""Prepare causal reference NAVs and native underlying targets, not portfolio profits."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals
from common import HERE, ROOT, PRIOR, read, save, sha, module

sys.path.insert(0, str(ROOT / "agent"))
from src.quantlib.strategy_allocation import allocation_features, allocate_strategies
from src.factors.registry import Registry


def main():
    assert not (HERE / "prepared.json").exists()
    p = read(HERE / "protocol.json")
    old = read(PRIOR / "prepared.json")
    for f, d in p["source_hashes"].items():
        assert sha(f) == d, f
    prep = {
        "protocol_sha256": sha(HERE / "protocol.json"),
        "source_hashes": p["source_hashes"],
        "prices": [],
        "markets": {},
        "events": old["events"],
        "hk_lots": old["hk_lots"],
        "calendars": old["calendars"],
        "input_hashes": {},
        "decision_hashes": {},
        "factor_registry": Registry().health(),
    }
    prices = {r["symbol"]: r for r in old["prices"]}
    decisions = {}
    allocation_log = {}
    allnativeinputs = {}
    for market, c in p["markets"].items():
        cal = xcals.get_calendar("XNYS" if market == "US" else "XHKG", start="2020-01-01", end="2027-01-01").sessions
        sessions = cal[(cal >= c["warmup_start"]) & (cal <= c["end"])]
        first = cal[cal < pd.Timestamp(c["start"])][-1]
        dates = pd.DatetimeIndex(
            [
                d
                for d in sessions
                if d >= first and str(d.date()) < c["end"] and cal[cal.get_loc(d) + 1].month != d.month
            ]
        )
        nav = pd.DataFrame(index=sessions)
        sleeves = []
        for k, row in enumerate(p["references"][market]):
            run = Path(row["run_dir"])
            config = read(run / "config.json")
            prov = read(run / "research_provenance.json")
            for f, d in prov["inputs"].items():
                assert sha(f) == d
                allnativeinputs[f] = d
            bridge = yaml.safe_load((run / "data_bridge.yaml").read_text())
            data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in bridge["sources"]}
            signal = module(f"{market}_sleeve_{k}", run / "code/signal_engine.py").SignalEngine().generate(data)
            target = pd.read_csv(run / "artifacts/target_positions.csv", index_col=0, parse_dates=True)
            for s in target:
                check_dates = target.index[target.index.astype(str).isin(config["rebalance_mask"])]
                assert np.allclose(
                    signal[s].shift(1).reindex(check_dates).fillna(0), target.loc[check_dates, s], atol=1e-9
                )
            sleeves.append(pd.DataFrame(signal).reindex(sessions).fillna(0))
            eq = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).equity
            nav[f"S{k}"] = eq.reindex(sessions)
        assert nav.notna().all().all()
        folder = HERE / "inputs" / market
        folder.mkdir(parents=True, exist_ok=True)
        nav.to_csv(folder / "reference_nav.csv", index_label="date")
        alloc = {}
        input_errors = {}
        for m in ["EQ", "IV60", "MOM6", "AAA", "FAA"]:
            try:
                alloc[m] = allocate_strategies(nav, dates, m, top_n=2)
            except ValueError as exc:
                alloc[m] = None
                input_errors[m] = str(exc)
        prep.setdefault("input_errors", {})[market] = input_errors
        for k, name in enumerate(c["sleeves"]):
            alloc[name] = pd.DataFrame(0.0, index=dates, columns=nav.columns)
            alloc[name].iloc[:, k] = 1.0
        # Pruning only all-zero target columns: no effect on full-universe stock selection.
        needed = {s for f in sleeves for s in f if f[s].ne(0).any()}
        needed |= {e["child"] for e in prep["events"][market] if e.get("child") and e["symbol"] in needed}
        needed = sorted(needed)
        decisions[market] = {}
        allocation_log[market] = {}
        for day in dates:
            label = str(day.date())
            allocations = {}
            allocation_log[market][label] = {
                m: {s: float(v) for s, v in a.loc[day].items()}
                if a is not None
                else {"status": "UNKNOWN_INPUT", "reason": input_errors[m]}
                for m, a in alloc.items()
            }
            for name, a in alloc.items():
                if a is None:
                    allocations[name] = {"status": "UNKNOWN_INPUT", "reason": input_errors[name]}
                    continue
                target = {
                    s: sum(
                        float(a.loc[day, f"S{k}"]) * float(sleeves[k].loc[day, s]) if s in sleeves[k] else 0
                        for k in range(3)
                    )
                    for s in needed
                }
                assert sum(target.values()) <= 1 + 1e-10
                allocations[name] = {"weights": {s[:-3]: v for s, v in target.items() if v > 0}}
            decisions[market][label] = {
                "execution_session": str(cal[cal.get_loc(day) + 1].date()),
                "allocations": allocations,
            }
        feature_names = ["mom6", "mom4", "vol60", "vol4", "corr4"]
        features = {n: pd.DataFrame(index=dates, columns=nav.columns, dtype=float) for n in feature_names}
        for day in dates:
            f = allocation_features(nav, day)
            for n in features:
                features[n].loc[day] = f[n]
        fdir = folder / "factors"
        fdir.mkdir(exist_ok=True)
        future = pd.DataFrame(index=dates, columns=nav.columns, dtype=float)
        for i, day in enumerate(dates):
            end = dates[i + 1] if i + 1 < len(dates) else sessions[-2]
            future.loc[day] = nav.loc[end] / nav.loc[day] - 1
        for n, frame in features.items():
            (frame if n.startswith("mom") else -frame).to_csv(fdir / (n + ".csv"))
        future.to_csv(fdir / "returns.csv")
        for k, f in enumerate(sleeves):
            f.to_csv(folder / f"sleeve_{k}.csv", index_label="date")
        for s in needed:
            r = prices[s]
            assert sha(r["path"]) == r["sha256"]
            f = pd.read_csv(r["path"], index_col=0, parse_dates=True)[
                ["open", "high", "low", "close", "volume"]
            ].reindex(sessions)
            for k in range(3):
                f[f"sleeve_{k}"] = sleeves[k][s] if s in sleeves[k] else 0.0
                f[f"nav_{k}"] = nav[f"S{k}"]
            f["allocation_decision"] = f.index.isin(dates).astype(int)
            path = folder / "prices" / (s + ".csv")
            path.parent.mkdir(exist_ok=True)
            f.to_csv(path, index_label="date")
            prep["prices"].append({"symbol": s, "path": str(path), "sha256": sha(path)})
        prep["markets"][market] = {
            "all_symbols": needed,
            "stock_symbols": needed,
            "dates": [str(d.date()) for d in dates],
            "pruned_zero_columns": sum(len(f.columns) for f in sleeves) - len(needed),
        }
    save(HERE / "inputs/decisions.json", decisions["US"])
    save(HERE / "inputs/decisions_HK.json", decisions["HK"])
    save(HERE / "inputs/allocation_weights.json", allocation_log)
    prep["decision_hashes"] = {str(f): sha(f) for f in (HERE / "inputs").glob("*.json")}
    prep["input_hashes"] = {str(f): sha(f) for f in (HERE / "inputs").rglob("*.csv")}
    prep["native_sleeve_input_hashes"] = allnativeinputs
    prep["allocator_sha256"] = sha(ROOT / "agent/src/quantlib/strategy_allocation.py")
    save(HERE / "prepared.json", prep)
    print({k: {"symbols": len(v["all_symbols"]), "decisions": len(v["dates"])} for k, v in prep["markets"].items()})


if __name__ == "__main__":
    main()
