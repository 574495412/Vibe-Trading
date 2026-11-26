"""Validate native loading and each exact generated policy without executing trades."""

from pathlib import Path
import sys
import os

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from build_signal import build_signal


def main():
    p = read(HERE / "protocol.json")
    prepared = read(HERE / "runtime/inputs_v1/prepared.json")
    for f, d in {**p["source_hashes"], **prepared["input_hashes"]}.items():
        assert sha(f) == d, f
    out = HERE / "runtime/preflight_v1"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_DATA_CACHE="false")
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.loaders.local_loader import DataLoader
    from backtest.runner import _load_module_from_file, _validate_signal_engine_class
    from backtest.engines.global_equity import GlobalEquityEngine
    checks = []
    for window, period in p["windows"]["HK"].items():
        parent = next(r for r in p["parents"] if r["window"] == window)
        run = Path(parent["run_dir"])
        cfg = read(run / "config.json")
        bridge = yaml.safe_load((run / "data_bridge.yaml").read_text())
        for source in bridge["sources"]:
            source["path"] = prepared["path_map"][source["path"]]
            source["columns"]["entry_direction14"] = "entry_direction14"
        bridge_path = out / (window + "_bridge.yaml")
        bridge_path.write_text(yaml.safe_dump(bridge))
        frames = DataLoader(config_path=bridge_path).fetch(cfg["codes"], cfg["start_date"], cfg["end_date"], interval="1D")
        assert set(frames) == set(cfg["codes"])
        for method in p["methods"]:
            source = out / f"{window}_{method}.py"
            source.write_text(build_signal((run / "code/signal_engine.py").read_text(), method))
            module = _load_module_from_file(source, "direction_preflight_" + window + method)
            _validate_signal_engine_class(module.SignalEngine)
            engine = module.SignalEngine()
            generated = engine.generate(frames)
            assert set(generated) == set(cfg["codes"])
            GlobalEquityEngine(cfg, market="hk")
            if method != "off":
                assert module.ENTRY_QUALITY == method
                expected = pd.DataFrame({s: f.entry_direction14 for s, f in frames.items()}).shift(1)
                for symbol in frames:
                    pd.testing.assert_series_equal(engine._entry_direction[symbol], expected[symbol])
                first = pd.Timestamp(period["start"])
                scores = {s: float(v.shift(1).loc[first]) for s,v in generated.items()}
                targets = engine.select_rebalance_targets_at(scores,frozenset(),first)
                assert all(np.isfinite(v) and v == .8/3 for v in targets.values())
            checks.append({"window":window,"method":method,"generated_source_sha256":sha(source),
                "native_loader_and_class_validation":True,"no_financial_execution":True})
    save(HERE / "preflight.json", {"checks":checks,"trade_count":0,"new_account_returns":0})
    print("Passed6 exact generated/native-loader contracts;0trades executed")


if __name__ == "__main__":
    main()
