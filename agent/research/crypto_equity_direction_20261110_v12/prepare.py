"""Reuse native liquidity factor; append features without rewriting financial inputs."""

import json
import os
from pathlib import Path
import sys

from common import HERE, ROOT, read, save, sha


def main():
    import numpy as np
    import pandas as pd
    import yaml
    import exchange_calendars as xcals

    p = read(HERE / "protocol.json")
    for f, digest in {**p["source_hashes"], **p["raw_input_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == digest, f
    out = HERE / "runtime/inputs_v1"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"), MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.factors.registry import Registry
    from src.factors.horizon_research import forward_labels
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    registry = Registry()
    parent = next(r for r in p["parents"] if r["window"] == "full")
    sources = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]
    frames = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    index = next(iter(frames.values())).index
    expected = xcals.get_calendar("XHKG", start="2017-01-01", end="2027-02-01").sessions
    expected = expected.difference(pd.to_datetime(["2023-07-17", "2023-09-01", "2023-09-08"]))
    assert index.equals(expected[(expected >= index[0]) & (expected <= index[-1])])
    assert all(f.index.equals(index) and index.is_unique for f in frames.values())
    members = [s for s, f in frames.items() if f.core_member.eq(1).any()]
    assert len(members) == 10
    close = pd.DataFrame({s: f.total_return for s, f in frames.items()})
    panel = {"close": close,
        "high": pd.DataFrame({s: f.high / f.close * f.total_return for s,f in frames.items()}),
        "low": pd.DataFrame({s: f.low / f.close * f.total_return for s,f in frames.items()})}
    factor = registry.compute("core_equity_directional_balance_14", panel)
    adx = registry.compute("core_equity_adx_14", panel)
    for symbol, frame in frames.items():
        np.testing.assert_allclose(adx[symbol],frame.entry_adx14,atol=1e-10,rtol=0,equal_nan=True)
    comparators = {"native_adx14": adx,
        "native_gtja191_172": registry.compute("gtja191_172",panel),
        "parent_riskadj_score": pd.DataFrame({s:f.riskadj_score for s,f in frames.items()})}
    dedup=[]
    for name, other in comparators.items():
        valid = factor[members].notna() & other[members].notna()
        correlation = factor[members].where(valid).corrwith(other[members].where(valid),axis=1).dropna()
        value = float(correlation.mean())
        dedup.append({"comparator":name,"mean_cross_section_pearson":value,"observations":len(correlation),"duplicate":abs(value)>=.99})
    save(HERE/"factor_dedup.json",dedup)
    assert not any(r["duplicate"] for r in dedup)
    factor.to_csv(out/"HK_direction14.csv")
    cut = index.searchsorted(pd.Timestamp("2024-07-01"))
    pd.testing.assert_frame_equal(registry.compute("core_equity_directional_balance_14", {k: v.iloc[:cut] for k, v in panel.items()}), factor.iloc[:cut])
    changed = {k: v.copy() for k, v in panel.items()}
    for f in changed.values():
        f.iloc[cut:] *= 10
    pd.testing.assert_frame_equal(registry.compute("core_equity_directional_balance_14", changed).iloc[:cut], factor.iloc[:cut])
    prep = {"path_map": {}, "input_hashes": {}, "factor_id": "core_equity_directional_balance_14", "members": members,
        "complete_venue_calendar": True, "native_factor_prefix_and_future_perturbation_passed": True}
    receipts, summaries, checks = [], [], []
    for window, period in p["windows"]["HK"].items():
        parent = next(r for r in p["parents"] if r["window"] == window)
        cfg = read(Path(parent["run_dir"]) / "config.json")
        sources = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]
        for source in sources:
            oldpath = Path(source["path"])
            old = pd.read_csv(oldpath, index_col=0, parse_dates=True)
            series = factor[source["symbol"]].reindex(old.index)
            target = out / "HK" / window / oldpath.name
            target.parent.mkdir(parents=True, exist_ok=True)
            lines = oldpath.read_text().splitlines()
            assert len(lines) == len(series) + 1
            content = [lines[0] + ",entry_direction14"] + [line + "," + (repr(float(v)) if pd.notna(v) else "")
                for line, v in zip(lines[1:], series, strict=True)]
            target.write_text("\n".join(content) + "\n")
            assert [line.rsplit(",", 1)[0] for line in target.read_text().splitlines()] == lines
            pd.testing.assert_frame_equal(pd.read_csv(target, index_col=0, parse_dates=True).drop(columns="entry_direction14"), old)
            prep["path_map"][str(oldpath)] = str(target)
            prep["input_hashes"][str(target)] = sha(target)
            checks.append({"symbol": source["symbol"], "window": window, "rows": len(old),
                "unknown_direction14": int(series.isna().sum()), "all_original_columns_exact": True})
        close = pd.DataFrame({s: frames[s].total_return for s in members})
        start = index.searchsorted(pd.Timestamp(period["start"])) - 1
        end = index.searchsorted(pd.Timestamp(period["end"]), side="right")
        for horizon in [5, 21]:
            labels = forward_labels(close, horizon, cfg["hk_corporate_actions"])
            dates = index[np.arange(start, end - horizon, horizon)]
            values, returns = factor.loc[dates, members], labels.loc[dates, members]
            both = values.notna() & returns.notna()
            folder = out / "HK" / window / "diagnostics" / str(horizon)
            folder.mkdir(parents=True)
            ffile, rfile = folder / "direction14.csv", folder / "returns.csv"
            values.where(both).to_csv(ffile)
            returns.where(both).to_csv(rfile)
            result = json.loads(FactorAnalysisTool().execute(factor_csv=str(ffile), return_csv=str(rfile),
                output_dir=str(folder / "artifacts/factor/direction14"), n_groups=5))
            receipt = {"market": "HK", "window": window, "horizon": horizon,
                "factor_sha256": sha(ffile), "return_sha256": sha(rfile), "result": result}
            receipts.append(receipt)
            save(out / "factor_tool_receipts.json", receipts)
            assert result["status"] == "ok", result
            summaries.append(receipt | {"predictive_power_gate": result["ic_mean"] > .03
                and result["ir"] > .5 and result["ic_positive_ratio"] > .55,
                "groups_are_unfunded_factor_diagnostics": True})
    assert len(receipts) == 4
    save(out / "prepared.json", prep)
    save(HERE / "preparation.json", {"prepared_sha256": sha(out / "prepared.json"), "factor_calls": 4,
        "original_columns_preserved": True, "checks": checks})
    save(HERE / "factor_summary.json", {"factor": "core_equity_directional_balance_14", "new_factor_zoo_entry": True,
        "signed_direction_HK_application": True, "diagnostics": summaries, "independent_oos": False})
    print("PREPARED22nativeinputCSVs;4nativefactoranalysis;0newaccountreturns")


if __name__ == "__main__":
    main()
