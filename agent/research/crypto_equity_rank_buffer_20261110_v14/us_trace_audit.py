"""Compare selectors on recorded native pretrade holdings;never simulate accounts."""

from pathlib import Path
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha
from build_signal import build_signal


def main():
    out = HERE / "runtime/us_trace_v1"
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.runner import _load_module_from_file, _validate_signal_engine_class
    from backtest.loaders.local_loader import DataLoader
    from backtest.engines.global_equity import GlobalEquityEngine
    from backtest.engines.base import _align

    parents = [
        r
        for r in read(HERE.parent / "crypto_equity_entry_quality_20261110_v8/results.json")["accounts"]
        if r["market"] == "US" and r["policy"] == "on"
    ]
    results = []
    for parent in parents:
        run = Path(parent["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        assert read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
        cfg = read(run / "config.json")
        original = run / "code/signal_engine.py"
        generated = out / (parent["key"] + ".py")
        generated.write_text(build_signal(original.read_text(), "buffer", 1.0))
        modules = [
            _load_module_from_file(f, "buffer_trace_" + str(i) + parent["key"])
            for i, f in enumerate([original, generated])
        ]
        for m in modules:
            _validate_signal_engine_class(m.SignalEngine)
        signals = [m.SignalEngine() for m in modules]
        frames = DataLoader(config_path=run / "data_bridge.yaml").fetch(
            cfg["codes"], cfg["start_date"], cfg["end_date"], interval="1D"
        )
        frames = GlobalEquityEngine(cfg, market="us").prepare_market_data(frames)
        generated_maps = [s.generate(frames) for s in signals]
        for symbol in generated_maps[0]:
            pd.testing.assert_series_equal(generated_maps[0][symbol], generated_maps[1][symbol])
        codes = sorted(generated_maps[0])
        _, _, _, scores, _ = _align(frames, generated_maps[0], codes)
        decisions = read(run / "verified_target_selections.json")
        actual = pd.read_csv(run / "artifacts/target_positions.csv", index_col=0)
        checks = []
        for observed in decisions:
            day = observed["date"]
            ts = pd.Timestamp(day)
            held = frozenset(observed["funded_incumbents"])
            values = scores.loc[ts].to_dict()
            a, b = [s.select_rebalance_targets_at(values, held, ts) for s in signals]
            recorded = actual.loc[day]
            recorded = {s: float(v) for s, v in recorded.items() if v != 0}
            assert a == recorded
            checks.append(
                {
                    "date": day,
                    "equal_to_recorded_native_targets": b == recorded,
                    "eligible_funded_incumbents": sorted(held),
                    "original_targets": a,
                    "buffer_targets": b,
                }
            )
        results.append(
            {
                "key": parent["key"],
                "original_run": str(run),
                "source_sha256": sha(original),
                "generated_source_sha256": sha(generated),
                "same_signal_values": True,
                "decision_count": len(checks),
                "changed_decisions": sum(not c["equal_to_recorded_native_targets"] for c in checks),
                "checks": checks,
            }
        )
        save(out / "progress.json", results)
        print(parent["key"], results[-1]["changed_decisions"], flush=True)
    save(
        HERE / "us_trace_audit.json",
        {
            "cases": results,
            "all8cases_unchanged": all(r["changed_decisions"] == 0 for r in results),
            "financial_backtests_executed": 0,
            "new_profit_claim": False,
            "scope": "Exact generated native selectors against observed native pretrade eligible funded holdings;not a counterfactual account",
        },
    )


if __name__ == "__main__":
    main()
