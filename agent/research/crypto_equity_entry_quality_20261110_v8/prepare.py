"""Native Registry/factor_analysis preparation, never portfolio simulation."""

from pathlib import Path
import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def main():
    import numpy as np
    import pandas as pd
    import yaml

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
    import exchange_calendars as xcals

    registry = Registry()
    nominal = pd.read_parquet(p["raw_nominal"])
    nominal["date"] = pd.to_datetime(nominal.date)
    history = pd.read_csv(p["raw_US_tri"], index_col=0, parse_dates=True)
    groups = {s + ".US": g.set_index("date") for s, g in nominal.groupby("historical_symbol")}
    prepared = {"input_hashes": {}, "path_map": {}, "markets": {}, "protocol_sha256": sha(HERE / "protocol.json")}
    receipts, summary, checks, dedup = [], [], [], []
    for market in p["windows"]:
        parent = next(r for r in p["parents"] if r["market"] == market and r["window"] == "full")
        sources = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]
        source_frames = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
        if market == "US":
            close = history.copy()
            high, low = close * np.nan, close * np.nan
            for symbol in close:
                g = groups[symbol]
                assert not g.index.duplicated().any() and g.package_label.nunique() == 1
                g = g.reindex(close.index)
                nom_close = pd.to_numeric(g.nominal_candidate_close, errors="coerce")
                high[symbol] = pd.to_numeric(g.nominal_candidate_high, errors="coerce").div(nom_close) * close[symbol]
                low[symbol] = pd.to_numeric(g.nominal_candidate_low, errors="coerce").div(nom_close) * close[symbol]
                old = source_frames[symbol]
                np.testing.assert_allclose(close[symbol].reindex(old.index), old.total_return,
                    atol=1e-8, rtol=1e-12, equal_nan=True)
                for field in ["open", "high", "low", "close"]:
                    np.testing.assert_allclose(pd.to_numeric(g["nominal_candidate_" + field], errors="coerce").reindex(old.index),
                        old[field], atol=1e-8, rtol=1e-12, equal_nan=True)
            members = list(close)
        else:
            close = pd.DataFrame({s: f.total_return for s, f in source_frames.items()})
            high = pd.DataFrame({s: f.high / f.close * f.total_return for s, f in source_frames.items()})
            low = pd.DataFrame({s: f.low / f.close * f.total_return for s, f in source_frames.items()})
            members = [s for s, f in source_frames.items() if f.core_member.eq(1).any()]
        expected = xcals.get_calendar("XNYS" if market == "US" else "XHKG",
            start="2017-01-01", end="2027-02-01").sessions
        if market == "HK":
            expected = expected.difference(pd.to_datetime(["2023-07-17", "2023-09-01", "2023-09-08"]))
        assert close.index.equals(expected[(expected >= close.index[0]) & (expected <= close.index[-1])])
        panel = {"high": high, "low": low, "close": close}
        factor = registry.compute("core_equity_adx_14", panel)
        cut = close.index.searchsorted(pd.Timestamp("2024-07-01"))
        prefix = registry.compute("core_equity_adx_14", {k: v.iloc[:cut] for k, v in panel.items()})
        pd.testing.assert_frame_equal(prefix, factor.iloc[:cut])
        perturbed = {k: v.copy() for k, v in panel.items()}
        for f in perturbed.values():
            f.iloc[cut:] *= 3
        pd.testing.assert_frame_equal(registry.compute("core_equity_adx_14", perturbed).iloc[:cut], prefix)
        comparator = registry.compute("gtja191_172", panel)
        valid = factor[members].notna() & comparator[members].notna()
        correlation = factor[members].where(valid).corrwith(comparator[members].where(valid), axis=1)
        value = float(correlation.dropna().mean())
        dedup.append({"market": market, "comparator": "gtja191_172", "mean_cross_section_pearson": value,
            "observations": int(correlation.notna().sum()), "duplicate": abs(value) >= .99,
            "not_equivalent_smoothing": True})
        save(out / (market + "_feature_axes.json"), {"rows": len(factor), "members": members,
            "first": str(factor.index[0].date()), "last": str(factor.index[-1].date())})
        factor.to_csv(out / (market + "_adx14.csv"))
        prepared["markets"][market] = {"members": members, "features": str(out / (market + "_adx14.csv")),
            "prefix_and_perturbation_pass": True, "observations": len(factor),
            "feature_basis": "same-row nominal HLC ratios times causal total-return close;not execution quotes"}
        for window, period in p["windows"][market].items():
            parent = next(r for r in p["parents"] if r["market"] == market and r["window"] == window)
            cfg = read(Path(parent["run_dir"]) / "config.json")
            sources = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]
            for source in sources:
                oldpath = Path(source["path"])
                if str(oldpath) in prepared["path_map"]:
                    continue
                old = pd.read_csv(oldpath, index_col=0, parse_dates=True)
                symbol = source["symbol"]
                series = factor[symbol].reindex(old.index) if symbol in factor else pd.Series(np.nan, index=old.index)
                target = out / market / window / oldpath.name
                target.parent.mkdir(parents=True, exist_ok=True)
                lines = oldpath.read_text().splitlines()
                assert len(lines) == len(series) + 1 and "entry_adx14" not in old
                text = [lines[0] + ",entry_adx14"] + [line + "," + (repr(float(x)) if pd.notna(x) else "")
                    for line, x in zip(lines[1:], series, strict=True)]
                target.write_text("\n".join(text) + "\n")
                # Original column text and parsed native values remain exact.
                assert [line.rsplit(",", 1)[0] for line in target.read_text().splitlines()] == lines
                pd.testing.assert_frame_equal(pd.read_csv(target, index_col=0, parse_dates=True).drop(columns="entry_adx14"), old)
                prepared["path_map"][str(oldpath)] = str(target)
                prepared["input_hashes"][str(target)] = sha(target)
                checks.append({"market": market, "window": window, "symbol": symbol,
                    "rows": len(old), "unknown_adx": int(series.isna().sum()), "original_columns_exact": True})
            start = close.index.searchsorted(pd.Timestamp(period["start"])) - 1
            end = close.index.searchsorted(pd.Timestamp(period["end"]), side="right")
            for horizon in [5, 21]:
                labels = forward_labels(close[members], horizon, cfg[market.lower() + "_corporate_actions"])
                positions = np.arange(start, end - horizon, horizon)
                dates = close.index[positions]
                values, returns = factor.loc[dates, members], labels.loc[dates, members]
                both = values.notna() & returns.notna()
                folder = out / market / window / "diagnostics" / str(horizon)
                folder.mkdir(parents=True)
                ffile, rfile = folder / "adx14.csv", folder / "returns.csv"
                values.where(both).to_csv(ffile)
                returns.where(both).to_csv(rfile)
                result = json.loads(FactorAnalysisTool().execute(factor_csv=str(ffile), return_csv=str(rfile),
                    output_dir=str(folder / "artifacts/factor/adx14"), n_groups=5))
                receipt = {"market": market, "window": window, "horizon": horizon, "rows": len(dates),
                    "factor_sha256": sha(ffile), "return_sha256": sha(rfile), "result": result}
                receipts.append(receipt)
                save(out / "factor_tool_receipts.json", receipts)
                assert result["status"] == "ok", result
                summary.append({k: v for k, v in receipt.items() if k != "result"} | {"result": result,
                    "predictive_power_gate": result["ic_mean"] > .03 and result["ir"] > .5 and result["ic_positive_ratio"] > .55,
                    "unfunded_group_diagnostics_not_account_returns": True})
            print("PREPARED", market, window, flush=True)
    assert len(receipts) == 8
    save(HERE / "factor_summary.json", {"factor_id": "core_equity_adx_14", "diagnostics": summary,
        "stage": "research", "conditional_entry_test_predeclared_regardless_raw_factor_gate": True,
        "independent_oos": False, "no_factor_sign_or_threshold_optimization": True})
    save(HERE / "dedup.json", dedup)
    save(HERE / "preparation_checks.json", checks)
    prepared["factor_receipts_sha256"] = sha(out / "factor_tool_receipts.json")
    save(out / "prepared.json", prepared)
    save(HERE / "preparation.json", {"factor_calls": 8, "prepared_sha256": sha(out / "prepared.json"),
        "all_original_execution_columns_exact": True, "new_accounts": 0})


if __name__ == "__main__":
    main()
