"""Native Registry and factor_analysis inputs; never portfolio simulation."""

import importlib.util
import json
import os
import sys
from common import HERE, ROOT, V2, ETF, HK, read, save, sha


def main():
    p = read(HERE / "protocol_v4.json")
    for file, digest in {**p["source_hashes"], **p["raw_input_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == digest, file
    out = HERE / "runtime/inputs_v4"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        MPLCONFIGDIR=str(out / "matplotlib"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    from src.factors.registry import Registry
    from src.factors.horizon_research import forward_labels
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    import exchange_calendars as xcals
    import pandas as pd
    import numpy as np

    reg = Registry()
    old = read(V2 / "runtime/inputs_v2/prepared.json")
    data = read(ETF / "data.json")
    admission = read(ETF / "data_admission_v2.json")
    assert (
        data["data_admission_sha256"] == sha(ETF / "data_admission_v2.json")
        and admission["status"] == "PASS_WITH_DECLARED_LIMITS"
    )
    prep = {
        "protocol_sha256": sha(HERE / "protocol_v4.json"),
        "input_hashes": dict(p["raw_input_hashes"]),
        "markets": {},
    }
    receipts = []
    summary = []
    dedup = []
    causal = []
    for market, rules in p["markets"].items():
        frames = {}
        events = []
        end = max(w["end"] for w in p["windows"].values())
        if market == "US":
            for symbol in rules["codes"]:
                s = symbol.removesuffix(".US")
                assert admission["quality"][s]["splits_reported"] == {}
                f = pd.DataFrame.from_dict(data["prices"][s], orient="index").astype(float)
                f.index = pd.to_datetime(f.index)
                f = f.sort_index().loc[rules["warmup_start"] : end].copy()
                f["dividend"] = 0.0
                for day, a in data["dividends"][s].items():
                    if pd.Timestamp(day) in f.index:
                        f.loc[day, "dividend"] = float(a["amount"])
                        events.append(
                            {
                                "symbol": symbol,
                                "date": day,
                                "kind": "dividend",
                                "amount": float(a["amount"]) * 0.7,
                                "pay_date": a["pay_date"],
                                "source": str(ETF / "issuer_data.json"),
                            }
                        )
                f["total_return"] = ((f.close + f.dividend) / f.close.shift()).iloc[1:].cumprod().reindex(f.index)
                f.loc[f.index[0], "total_return"] = 1.0
                frames[symbol] = f
            # Reconstruct shared funds exactly from the issuer-frozen source used in earlier native accounts.
            for s in ["QUAL.US", "MTUM.US", "SPY.US"]:
                prev = pd.read_csv(old["markets"][market]["full"]["inputs"][s], index_col=0, parse_dates=True)
                np.testing.assert_allclose(
                    frames[s][["open", "close", "high", "low", "volume"]],
                    prev[["open", "close", "high", "low", "volume"]],
                    rtol=1e-12,
                    atol=1e-12,
                )
                np.testing.assert_allclose(
                    frames[s].total_return / frames[s].total_return.iloc[0],
                    prev.total_return / prev.total_return.iloc[0],
                    rtol=1e-12,
                    atol=1e-12,
                )
        else:
            tr = pd.read_csv(HK / "inputs_v3/total_return.csv", index_col=0, parse_dates=True)
            for s in rules["codes"]:
                f = pd.read_csv(HK / "inputs_v3" / (s + ".csv"), index_col=0, parse_dates=True)
                f["total_return"] = tr[s]
                frames[s] = f.loc[rules["warmup_start"] : end].copy()
            events = [e for e in read(HK / "inputs_v3/events.json") if e["symbol"] in rules["codes"]]
        index = next(iter(frames.values())).index
        expected = xcals.get_calendar(
            "XNYS" if market == "US" else "XHKG", start="2017-01-01", end="2027-02-01"
        ).sessions
        if market == "HK":
            expected = expected.difference(pd.to_datetime(["2023-07-17", "2023-09-01", "2023-09-08"]))
        assert index.equals(expected[(expected >= index[0]) & (expected <= index[-1])])
        for s, f in frames.items():
            assert f.index.equals(index) and index.is_unique and index.is_monotonic_increasing
            assert np.isfinite(f[["open", "high", "low", "close", "volume"]]).all().all() and f.volume.gt(0).all()
            assert not np.isinf(f.total_return).any()
        close = pd.DataFrame({s: f.total_return for s, f in frames.items()})
        bench = pd.DataFrame({s: close[rules["benchmark_symbol"]] for s in close})
        scores = {
            name: reg.compute(fid, {"close": close, "benchmark_close": bench}) for name, fid in p["factor_ids"].items()
        }
        # Future perturbation and prefix checks are input-causality checks, never return evidence.
        cut = index.searchsorted(pd.Timestamp("2024-07-01"))
        for name, fid in p["factor_ids"].items():
            prefix = reg.compute(fid, {"close": close.iloc[:cut], "benchmark_close": bench.iloc[:cut]})
            pd.testing.assert_frame_equal(prefix, scores[name].iloc[:cut])
        common = scores["riskadj_score"].notna()
        for score in scores.values():
            common &= score.notna()
        ranks = {n: s.where(common).rank(axis=1, pct=True) for n, s in scores.items()}
        diagnostics = {
            **scores,
            "maxblend": (ranks["riskadj_score"] + ranks["max7_score"]) / 2,
            "salienceblend": (ranks["riskadj_score"] + ranks["salience_score"]) / 2,
        }
        monthly = pd.Series(index.to_period("M"), index=index).ne(
            pd.Series(index.to_period("M"), index=index).shift(-1)
        )
        active_months = index[monthly & (index >= pd.Timestamp(p["windows"]["full"]["start"]))]
        comparators = {
            "core_equity_max_month": reg.compute(
                "core_equity_max_month", {"close": close, "total_return": close.pct_change(fill_method=None)}
            ),
            "core_low_volatility_63": reg.compute("core_low_volatility_63", {"close": close}),
        }
        for factor in ["max7_score", "salience_score"]:
            for name, other in comparators.items():
                a = scores[factor].loc[active_months, rules["members"]]
                b = other.loc[active_months, rules["members"]]
                both = a.notna() & b.notna()
                corr = (
                    a.where(both)
                    .rank(axis=1)
                    .corrwith(b.where(both).rank(axis=1), axis=1)
                    .where(both.sum(axis=1) >= 5)
                    .dropna()
                )
                value = float(corr.mean()) if len(corr) else None
                dedup.append(
                    {
                        "market": market,
                        "factor": factor,
                        "comparator": name,
                        "mean_cross_section_spearman": value,
                        "observations": len(corr),
                        "classification": "UNKNOWN"
                        if value is None
                        else "DUPLICATE"
                        if abs(value) >= 0.99
                        else "VARIANT"
                        if abs(value) >= 0.90
                        else "BELOW_VARIANT_THRESHOLD",
                    }
                )
        prep["markets"][market] = {}
        for window, period in p["windows"].items():
            first = index.searchsorted(pd.Timestamp(period["start"]))
            assert str(index[first].date()) == period["start"]
            decision_start = index[first - 1]
            assert monthly.loc[decision_start]
            for score in scores.values():
                assert score.loc[decision_start:, rules["members"]].notna().all().all()
            folder = out / market / window
            folder.mkdir(parents=True)
            inputs = {}
            for s, raw in frames.items():
                f = raw.copy()
                f["month_end"] = monthly.astype(int)
                f["active"] = (index >= decision_start).astype(int)
                f["pool_member"] = int(s in rules["members"])
                f["allocation_weight"] = 0.5 if market == "US" and s in ["QUAL.US", "MTUM.US"] else 0.0
                for name, score in scores.items():
                    f[name] = score[s]
                path = folder / (s + ".csv")
                f.to_csv(path, index_label="date")
                inputs[s] = str(path)
                prep["input_hashes"][str(path)] = sha(path)
            prev = old["markets"][market][window]
            prep["markets"][market][window] = {
                "inputs": inputs,
                "events": events,
                "settlement_dates": prev["settlement_dates"],
                "monthly_execution": prev["monthly_execution"],
                "lots": prev["lots"],
                "decision_start": str(decision_start.date()),
            }
            for horizon in p["diagnostic_horizons"]:
                labels = forward_labels(close[rules["members"]], horizon, events)
                positions = np.arange(first - 1, len(index) - horizon, horizon)
                dates = index[positions]
                diag = folder / "diagnostics" / str(horizon)
                diag.mkdir(parents=True)
                for name in p["diagnostic_factors"]:
                    factor = diagnostics[name].loc[dates, rules["members"]]
                    returns = labels.loc[dates]
                    both = factor.notna() & returns.notna()
                    factorfile = diag / (name + ".csv")
                    returnfile = diag / (name + "_returns.csv")
                    factor.where(both).to_csv(factorfile)
                    returns.where(both).to_csv(returnfile)
                    artifact = diag / "artifacts/factor" / name
                    result = json.loads(
                        FactorAnalysisTool().execute(
                            factor_csv=str(factorfile), return_csv=str(returnfile), output_dir=str(artifact), n_groups=5
                        )
                    )
                    receipt = {
                        "market": market,
                        "window": window,
                        "horizon": horizon,
                        "factor": name,
                        "rows": len(dates),
                        "factor_sha256": sha(factorfile),
                        "return_sha256": sha(returnfile),
                        "result": result,
                    }
                    receipts.append(receipt)
                    ic = read(artifact / "ic_summary.json") if (artifact / "ic_summary.json").exists() else {}
                    group = (
                        pd.read_csv(artifact / "group_equity.csv", index_col=0)
                        if (artifact / "group_equity.csv").exists()
                        else pd.DataFrame()
                    )
                    summary.append(
                        {k: v for k, v in receipt.items() if k != "result"}
                        | {
                            "status": result.get("status"),
                            "ic_summary": ic,
                            "group_terminal": {c: float(group[c].iloc[-1]) for c in group} if len(group) else {},
                            "groups_unfunded_diagnostics_not_account_returns": True,
                            "minimum_names": len(rules["members"]),
                        }
                    )
            spec = importlib.util.spec_from_file_location("lottery_signal", HERE / "signal_engine.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.MARKET = market
            dm = {s: pd.read_csv(f, index_col=0, parse_dates=True) for s, f in inputs.items()}
            for policy in p["policies"][market]:
                module.POLICY = policy
                panel = module.SignalEngine().generate_target_panel(dm)
                short = module.SignalEngine().generate_target_panel({s: f.iloc[:cut] for s, f in dm.items()})
                pd.testing.assert_frame_equal(panel.iloc[:cut], short)
                assert panel.ge(0).all().all() and panel.sum(axis=1).le(1 + 1e-12).all()
                causal.append(
                    {"market": market, "window": window, "policy": policy, "prefix_equal": True, "bounds_pass": True}
                )
            print("PREPARED", market, window, flush=True)
    assert len(receipts) == 40
    save(out / "factor_tool_receipts.json", receipts)
    save(
        HERE / "factor_summary.json", {"diagnostics": summary, "independent_oos": False, "no_parameter_selection": True}
    )
    save(HERE / "dedup.json", {"comparisons": dedup, "not_independent_discovery": True})
    save(HERE / "causality.json", {"targets": causal, "registry_prefix_checks": 6, "not_profit_evidence": True})
    prep["factor_receipts_sha256"] = sha(out / "factor_tool_receipts.json")
    save(out / "prepared.json", prep)
    save(
        HERE / "preparation.json",
        {"prepared_sha256": sha(out / "prepared.json"), "factor_calls": len(receipts), "new_accounts": 0},
    )


if __name__ == "__main__":
    main()
