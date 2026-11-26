"""Freeze real-source dividend mechanics, never select by portfolio performance."""
from copy import deepcopy
import csv
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists()
    assert read(HERE / "fx_validation.json")["status"] == "PASS_SOURCE_AND_PER_SHARE_ONLY"
    prior = HERE.parent / "crypto_equity_dividend_sources_20261110_v17"
    complete = read(prior / "completion.json")
    protected = {**complete["frozen_hashes"], **complete["evidence_hashes"], str(prior / "completion.json"): sha(prior / "completion.json")}
    for file, digest in protected.items():
        assert sha(file) == digest, file
    # No owner implementation changed. Verify rather than relabel/repeat the
    # predecessor's 717-test run as a new run.
    tests = read(prior / "runtime/native_validation/test_receipt.json")
    assert tests["exit_code"] == 0
    book = ROOT / "agent/backtest/engines/timed_dividends.py"
    assert sha(book) == complete["frozen_hashes"][str(book)]
    old = HERE.parent / "crypto_equity_rank_buffer_20261110_v14"
    parent = next(r for r in read(old / "results.json")["accounts"] if r["key"] == "HK_full_off_standard_gross")
    run = Path(parent["run_dir"])
    cfg = read(run / "config.json")
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    facts = [r for r in read(prior / "bank_event_facts.json") if r["final_amount_not_usable_at_ex_open"]]
    events = {r["event_id"]: r["technical_config"] for r in read(prior / "native_schema_probe_v2.json")["rows"]}
    observed = read(HERE / "weekly_fx_observations.json")
    quotes = [{k: q[k] for k in ["currency", "date", "known_date", "hkd_per_unit", "source"]} for q in observed]
    folder = HERE / "runtime/inputs_v1"
    folder.mkdir(parents=True, exist_ok=False)
    paths, axes = {}, {}
    for symbol in sorted({f["symbol"] for f in facts}):
        source = next(s for s in sources if s["symbol"] == symbol)
        origin = Path(source["path"])
        protected[str(origin)] = sha(origin)
        with origin.open(newline="") as stream:
            reader = csv.reader(stream)
            columns = next(reader)
            keep = [columns.index(k) for k in ["date", "open", "high", "low", "close", "volume"]]
            rows = [[row[i] for i in keep] + ["1.0"] for row in reader]
        file = folder / (symbol + ".csv")
        with file.open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(["date", "open", "high", "low", "close", "volume", "allocation_weight"])
            writer.writerows(rows)
        actual = pd.read_csv(file, index_col=0, parse_dates=True)
        nominal = pd.read_csv(origin, index_col=0, parse_dates=True)[["open", "high", "low", "close", "volume"]]
        pd.testing.assert_frame_equal(actual.drop(columns="allocation_weight"), nominal)
        assert actual.index.is_unique and actual.index.is_monotonic_increasing and actual.notna().all().all()
        axes[symbol] = actual.index
        paths[symbol] = str(file)
    signal = HERE / "fixture_signal.py"
    signal.write_text('class SignalEngine:\n    def generate(self, data_map):\n        return {s: f.allocation_weight for s, f in data_map.items()}\n')
    cases = []
    catalog = read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json")
    for fact in facts:
        symbol, ex = fact["symbol"], fact["ex_date"]
        sessions = axes[symbol]
        i = sessions.get_loc(pd.Timestamp(ex))
        after_pay = sessions.searchsorted(pd.Timestamp(fact["pay_date"]), side="right")
        start, buy, end = [str(sessions[j].date()) for j in [i-2, i-1, after_pay+1]]
        assert not [e for e in catalog if e["symbol"] == symbol and start <= e["date"] <= end and e["event_id"] != fact["event_id"]]
        for tax in [0, .1, .2]:
            event = dict(events[fact["event_id"]], withholding_rate=tax,
                tax_source=f"Explicit {tax:.0%} engineering sensitivity, not actual user identity or a tax recommendation")
            config = {"codes": [symbol], "start_date": start, "end_date": end,
                "evaluation_start_date": buy, "source": "local", "interval": "1D", "initial_cash": 100000,
                "position_adjustment": "rebalance", "rebalance_mask": [buy], "leverage": 1,
                "hk_cash_account": True, "hk_require_explicit_lots": True,
                "hk_lot_sizes": {symbol: cfg["hk_lot_sizes"][symbol]},
                "hk_all_in_fee_bps": cfg["hk_all_in_fee_bps"], "hk_minimum_fee": cfg["hk_minimum_fee"],
                "slippage_hk": cfg["slippage_hk"], "equity_max_previous_volume_fraction": .001,
                "hk_dividend_contract": "timed_v1", "hk_corporate_actions": [event],
                "hk_unknown_cash_claim_value": "gross", "hk_dividend_fx_observations": quotes,
                "hk_dividend_fx_max_age_days": 14, "hk_settlement_dates": cfg["hk_settlement_dates"]}
            cases.append({"key": f"real_{symbol}_{ex}_tax{int(tax*100)}", "kind": "real_source_engineering", "market": "HK",
                "event_id": fact["event_id"], "config": config, "bridge": {"sources": [{"symbol": symbol, "type": "csv", "path": paths[symbol],
                    "columns": {"allocation_weight": "allocation_weight"}}]}, "signal_path": str(signal)})
    base = cases[0]
    cutoff = "2025-12-04"
    assert base["event_id"] == "0939.HK:2025-12-03:dividend"
    for kind in ["future_FX", "future_final_amount"]:
        case = deepcopy(base)
        case.update(key=base["key"] + "_" + kind, kind=kind + "_perturbation", parent_key=base["key"], causal_cutoff=cutoff)
        if kind == "future_FX":
            for q in case["config"]["hk_dividend_fx_observations"]:
                if q["known_date"] >= cutoff:
                    q["hkd_per_unit"] *= 3
        else:
            case["config"]["hk_corporate_actions"][0]["final_hkd_amount"] *= 10
        cases.append(case)
    assert len(cases) == 20
    source_files = [f for f in HERE.iterdir() if f.is_file() and f.suffix in {".py", ".json", ".csv"}]
    source_files += [f for f in (HERE / "sources").rglob("*") if f.is_file()]
    source_files += [ROOT / f for f in ["pyproject.toml", "agent/backtest/engines/base.py", "agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/global_equity.py", "agent/backtest/engines/timed_dividends.py", "agent/src/tools/backtest_tool.py",
        "agent/src/tools/autopilot_tool.py", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
    p = {"schema": "real-source-dividend-FX-engineering.v18", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "owner_version": "0.1.18", "rules": read(HERE / "source_plan.json"), "cases": cases,
        "expected_native_runs": 20, "real_source_sensitivities": 18, "causal_perturbations": 2,
        "financial_parity_files": [], "source_hashes": {str(f): sha(f) for f in source_files},
        "input_hashes": {str(f): sha(f) for f in folder.iterdir()}, "protected_hashes": protected,
        "inherited_test_receipt": {"path": str(prior / "runtime/native_validation/test_receipt.json"), "sha256": sha(prior / "runtime/native_validation/test_receipt.json"),
            "reused_after_owner_hash_check": True, "new_test_run": False},
        "new_alpha_candidates": 0, "corrected_whole_universe_performance": "UNKNOWN", "all_artifacts_disabled": True}
    save(HERE / "protocol.json", p)
    print({"cases": 20, "inputs": 3, "source_files": len(p["source_hashes"]), "protected_files": len(protected)})


if __name__ == "__main__":
    main()
