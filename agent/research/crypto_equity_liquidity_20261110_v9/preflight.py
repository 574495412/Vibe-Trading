"""Exercise the owning native local loader and concrete signal before accounts."""

import os
from pathlib import Path
import sys
import types

from common import HERE, ROOT, read, save


def main():
    import pandas as pd
    import yaml

    p = read(HERE / "protocol.json")
    prep = read(HERE / "runtime/inputs_v1/prepared.json")
    folder = HERE / "runtime/native_loader_preflight_v1"
    folder.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(folder), VIBE_TRADING_DATA_CACHE="false",
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    from backtest.loaders.local_loader import DataLoader
    checks = []
    for market in p["windows"]:
        for window in p["windows"][market]:
            parent = next(r for r in p["parents"] if r["market"] == market and r["window"] == window)
            bridge = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())
            for source in bridge["sources"]:
                source["path"] = prep["path_map"][source["path"]]
                source.setdefault("columns", {})["entry_turnover20"] = "entry_turnover20"
            bridgefile = folder / (market + "_" + window + ".yaml")
            bridgefile.write_text(yaml.safe_dump(bridge))
            os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridgefile)
            reset_env_config()
            start = min(pd.read_csv(s["path"], usecols=[0]).iloc[0, 0] for s in bridge["sources"])
            loaded = DataLoader().fetch([s["symbol"] for s in bridge["sources"]], start,
                p["windows"][market][window]["end"], interval="1D")
            assert loaded
            for source in bridge["sources"]:
                symbol = source["symbol"]
                if symbol not in loaded:
                    continue
                actual = loaded[symbol]
                assert "entry_turnover20" in actual
                expected = pd.read_csv(source["path"], index_col=0, parse_dates=True).entry_turnover20.reindex(actual.index)
                pd.testing.assert_series_equal(actual.entry_turnover20, expected, check_freq=False)
            template = (HERE / (market.lower() + "_signal.py")).read_text()
            assert template.count('LIQUIDITY_FILTER = "off"') == 1
            quality = pd.DataFrame({s: f.entry_turnover20.where(f.core_member.eq(1)) for s, f in loaded.items()}).shift(1)
            for policy in ["off", "on"]:
                configured = template.replace('LIQUIDITY_FILTER = "off"', f"LIQUIDITY_FILTER = {policy!r}")
                module = types.ModuleType("native_quality_" + market + "_" + policy)
                exec(compile(configured, "<native-generated-case>", "exec"), module.__dict__)
                assert module.LIQUIDITY_FILTER == policy
                signal = module.SignalEngine()
                generated = signal.generate(loaded)
                shifted_scores = pd.DataFrame(generated).shift(1).fillna(0.)
                for symbol in loaded:
                    pd.testing.assert_series_equal(signal._liquidity[symbol], quality[symbol])
                    assert symbol in generated
                # Exercise the actual generated method at every scheduled
                # execution clock before launching a financial subprocess.
                cfg = read(Path(parent["run_dir"]) / "config.json")
                for day in cfg["rebalance_mask"]:
                    ts = pd.Timestamp(day)
                    if ts not in quality.index:
                        continue
                    scores = shifted_scores.loc[ts].to_dict()
                    selected = signal.select_rebalance_targets_at(scores, frozenset(), ts)
                    assert sum(selected.values()) <= 1 + 1e-9
            checks.append({"market": market, "window": window, "loaded_symbols": len(loaded),
                "explicit_feature_mapping_passed": True, "native_generate_passed": True,
                "complete_union_session_feature_lag_passed": True, "portfolio_returns_computed": False})
            print("PREFLIGHT", market, window, len(loaded), flush=True)
    save(HERE / "native_loader_preflight.json", checks)


if __name__ == "__main__":
    main()
