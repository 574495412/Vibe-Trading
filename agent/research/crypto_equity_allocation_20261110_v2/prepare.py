"""Native Registry/factor_analysis and input preparation, never account simulation."""

from datetime import datetime, timezone
import json
import os
import sys

from common import HERE, ROOT, SOURCE, HK_SOURCE, read, save, sha


def main():
    protocol = read(HERE / "protocol_v2.json")
    for path, digest in {**protocol["source_hashes"], **protocol["raw_input_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest, path
    out = HERE / "runtime/inputs_v2"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
                      VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.factors.registry import Registry
    from src.factors.horizon_research import forward_labels
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    import numpy as np
    import pandas as pd

    source, hk = read(SOURCE / "prepared.json"), read(HK_SOURCE / "prepared.json")
    original = {r["symbol"]: r for r in source["prices"]}
    prepared = {"markets": {}, "protocol_sha256": sha(HERE / "protocol_v2.json"), "input_hashes": dict(protocol["raw_input_hashes"])}
    receipts, summaries = [], []
    reg = Registry()
    for market, rules in protocol["markets"].items():
        if market == "US":
            frames = {s: pd.read_csv(original[s]["path"], index_col=0, parse_dates=True).loc[rules["warmup_start"]:] for s in rules["codes"]}
            events, settlement = source["events"][market], source["calendars"][market]["settlement_dates"]
            lots = {}
        else:
            tr = pd.read_csv(HK_SOURCE / "inputs_v3/total_return.csv", index_col=0, parse_dates=True)
            frames = {}
            for s in rules["codes"]:
                f = pd.read_csv(HK_SOURCE / "inputs_v3" / (s + ".csv"), index_col=0, parse_dates=True)
                f["total_return"] = tr[s].reindex(f.index)
                frames[s] = f
            events, settlement = read(HK_SOURCE / "inputs_v3/events.json"), hk["settlement_dates"]
            lots = {s: hk["lots"][s] for s in rules["codes"]}
        end = max(w["end"] for w in protocol["windows"].values())
        frames = {s: f.loc[rules["warmup_start"]:end].copy() for s, f in frames.items()}
        index = next(iter(frames.values())).index
        for symbol, frame in frames.items():
            assert frame.index.equals(index) and index.is_unique and index.is_monotonic_increasing
            assert np.isfinite(frame[["open", "close", "high", "low", "volume"]]).all().all()
            assert not np.isinf(frame.total_return).any()
            assert frame.volume.gt(0).all()
        close = pd.DataFrame({s: f.total_return for s, f in frames.items()})
        benchmark = pd.DataFrame({s: close[rules["benchmark_symbol"]] for s in close})
        scores = {
            "riskadj_score": reg.compute(protocol["factor_ids"][0], {"close": close}),
            "relative_strength": reg.compute(protocol["factor_ids"][1], {"close": close, "benchmark_close": benchmark}),
        }
        # A common benchmark creates no new cross-sectional order information.
        mom30 = close.div(close.shift(30)).sub(1)
        np.testing.assert_array_equal(scores["relative_strength"].rank(axis=1).to_numpy()[31:],
            mom30.where(scores["relative_strength"].notna()).rank(axis=1).to_numpy()[31:])
        events = [e for e in events if e["symbol"] in rules["codes"]]
        label = forward_labels(close[rules["members"]], 21, events)
        prepared["markets"][market] = {}
        for window, period in protocol["windows"].items():
            first = index.searchsorted(pd.Timestamp(period["start"]))
            assert str(index[first].date()) == period["start"] and first > 0
            decision_start = index[first - 1]
            monthly = pd.Series(index.to_period("M"), index=index).ne(pd.Series(index.to_period("M"), index=index).shift(-1))
            assert monthly.loc[decision_start]
            monthly_exec = [str(index[i + 1].date()) for i in range(len(index) - 1) if monthly.iloc[i] and period["start"] <= str(index[i + 1].date()) <= period["end"]]
            inputs = {}
            folder = out / market / window
            folder.mkdir(parents=True)
            for symbol, raw in frames.items():
                f = raw.copy()
                f["month_end"] = monthly.astype(int)
                f["active"] = (index >= decision_start).astype(int)
                f["core_member"] = int(symbol in rules["members"])
                f["allocation_weight"] = 0.5 if market == "US" and symbol in rules["members"] else 0.0
                for name, score in scores.items():
                    f[name] = score[symbol].reindex(f.index)
                path = folder / (symbol + ".csv")
                f.to_csv(path, index_label="date")
                inputs[symbol] = str(path)
                prepared["input_hashes"][str(path)] = sha(path)
            prepared["markets"][market][window] = {"inputs": inputs, "events": events, "settlement_dates": settlement,
                "monthly_execution": monthly_exec, "lots": lots, "decision_start": str(decision_start.date())}
            sample_positions = np.arange(first - 1, len(index) - 21, 21)
            sample = index[sample_positions]
            ends = index[sample_positions + 21]
            for segment, take in {"all": np.ones(len(sample), dtype=bool), "before2024": ends < pd.Timestamp("2024-01-01"),
                                  "from2024": sample >= pd.Timestamp("2024-01-01")}.items():
                dates = sample[take]
                diag = folder / "diagnostics" / segment
                diag.mkdir(parents=True)
                returns = label.reindex(dates)
                labelfile = diag / "returns.csv"
                returns.to_csv(labelfile)
                for name, score in scores.items():
                    factor = score[rules["members"]].reindex(dates)
                    both = factor.notna() & returns.notna()
                    factorfile = diag / (name + ".csv")
                    labelfile = diag / (name + "_returns.csv")
                    factor.where(both).to_csv(factorfile)
                    returns.where(both).to_csv(labelfile)
                    result = json.loads(FactorAnalysisTool().execute(factor_csv=str(factorfile), return_csv=str(labelfile),
                        output_dir=str(diag / "artifacts/factor" / name), n_groups=5))
                    row = {"market": market, "window": window, "segment": segment, "factor": name,
                           "names": len(rules["members"]), "rows": len(dates), "factor_sha256": sha(factorfile),
                           "return_sha256": sha(labelfile), "result": result}
                    receipts.append(row)
                    summaryfile = diag / "artifacts/factor" / name / "ic_summary.json"
                    row_summary = read(summaryfile) if summaryfile.exists() else {}
                    summaries.append({k: v for k, v in row.items() if k != "result"} | {"status": result.get("status"), "ic_summary": row_summary,
                        "minimum_cross_section_met": len(rules["members"]) >= 5, "selection_used": False})
            print("PREPARED", market, window, "sessions", len(index), flush=True)
    save(out / "factor_tool_receipts.json", receipts)
    save(HERE / "factor_summary.json", {"diagnostics": summaries, "factor_selection": False, "us_insufficient_names": True,
        "relative_strength_same_rank_as_momentum30": True, "diagnostic_only_no_account_returns": True})
    prepared["factor_receipts_sha256"] = sha(out / "factor_tool_receipts.json")
    save(out / "prepared.json", prepared)
    save(HERE / "preparation.json", {"at_utc": datetime.now(timezone.utc).isoformat(), "prepared_sha256": sha(out / "prepared.json"),
         "factor_calls": len(receipts), "native_accounts_run": 0})


if __name__ == "__main__":
    main()
