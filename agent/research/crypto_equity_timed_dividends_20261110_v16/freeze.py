"""Freeze native engineering validation; no historical strategy/data repairs."""
from datetime import datetime, timezone
import os
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists()
    tests = read(HERE / "runtime/validation/test_receipt.json")
    assert tests["exit_code"] == 0
    old = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
    parents = [r for r in read(old / "results.json")["accounts"]
               if (r["market"] == "US" and r["policy"] == "on") or (r["market"] == "HK" and r["policy"] == "off")]
    assert len(parents) == 16 and all(r["complete"] for r in parents)
    folder = HERE / "runtime/inputs_v1"
    folder.mkdir(parents=True, exist_ok=False)
    cases, inputs, protected = [], {}, {}
    parity_files = ["equity.csv", "fills.jsonl", "target_positions.csv", "positions.csv",
                    "cash_account_journal.json", "corporate_action_journal.json", "trades.csv", "campaigns.json"]
    for parent in parents:
        run = Path(parent["run_dir"])
        bridge = yaml.safe_load((run / "data_bridge.yaml").read_text())
        for source in bridge["sources"]:
            origin = source["path"]
            if origin not in inputs:
                target = folder / (sha(origin) + "_" + Path(origin).name)
                if not target.exists():
                    os.link(origin, target)
                assert sha(target) == sha(origin)
                inputs[origin] = str(target)
            source["path"] = inputs[origin]
        for path in [run / "config.json", run / "data_bridge.yaml", run / "code/signal_engine.py",
                     *[run / "artifacts" / name for name in parity_files]]:
            protected[str(path)] = sha(path)
        cases.append({"key": "legacy_" + parent["key"], "kind": "legacy_replication", "market": parent["market"],
                      "parent_run_dir": str(run), "config": read(run / "config.json"), "bridge": bridge,
                      "signal_path": str(run / "code/signal_engine.py")})
    index = pd.bdate_range("2025-01-01", "2025-01-20")
    fixture_sources = []
    for symbol, price in [("0005.HK", 100.), ("0001.HK", 10.)]:
        frame = pd.DataFrame({"open": price, "high": price, "low": price, "close": price,
                              "volume": 100000., "allocation_weight": 1. if symbol == "0005.HK" else 0.}, index=index)
        if symbol == "0005.HK":
            frame.loc["2025-01-06":, ["open", "high", "low", "close"]] = 92.
        frame.loc["2025-01-09":, "allocation_weight"] = .8 if symbol == "0005.HK" else .2
        file = folder / ("fixture_" + symbol + ".csv")
        frame.to_csv(file, index_label="date")
        fixture_sources.append({"symbol": symbol, "type": "csv", "path": str(file),
                                "columns": {"allocation_weight": "allocation_weight"}})
    signal = HERE / "fixture_signal.py"
    signal.write_text('class SignalEngine:\n    def generate(self, data_map):\n        return {s: f.allocation_weight for s, f in data_map.items()}\n')
    event = {"symbol": "0005.HK", "date": "2025-01-06", "kind": "dividend", "dividend_id": "technical-fixture-1",
             "announcement_date": "2025-01-02", "declared_currency": "USD", "declared_amount": 1.,
             "withholding_rate": .1, "tax_source": "synthetic explicit tax scenario, not user tax identity",
             "pay_date": "2025-01-10", "pay_notice_date": "2025-01-02", "pay_source": "synthetic issuer notice",
             "final_hkd_amount": 8.2, "conversion_date": "2025-01-08", "conversion_known_date": "2025-01-08",
             "conversion_source": "synthetic conversion notice", "source": "synthetic dividend declaration"}
    for currency, late in [("USD", False), ("USD", True), ("CNY", False), ("HKD", False)]:
        ev = dict(event, declared_currency=currency)
        if late:
            ev["pay_notice_date"] = "2025-01-09"
        if currency == "CNY":
            ev.update(declared_amount=2., final_hkd_amount=2.2)
        if currency == "HKD":
            ev["declared_amount"] = 2.
            for name in ["final_hkd_amount", "conversion_date", "conversion_known_date", "conversion_source"]:
                del ev[name]
        rates = [7.8, 8., 7.9, 9.9] if currency == "USD" else [1.08, 1.09, 1.10, 1.11]
        quotes = [{"currency": currency, "date": d, "known_date": d, "hkd_per_unit": rate,
                   "source": "synthetic observed closing FX"}
                  for d, rate in zip(["2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"], rates)] if currency != "HKD" else []
        config = {"codes": ["0005.HK", "0001.HK"], "start_date": "2025-01-01", "end_date": "2025-01-20",
                  "evaluation_start_date": "2025-01-02", "source": "local", "interval": "1D", "initial_cash": 1000,
                  "position_adjustment": "rebalance", "rebalance_mask": ["2025-01-02", "2025-01-10"], "leverage": 1,
                  "cash_rebalance_retry_sessions": 5, "hk_cash_account": True, "hk_require_explicit_lots": True,
                  "hk_lot_sizes": {"0005.HK": 1, "0001.HK": 1}, "hk_all_in_fee_bps": 0, "hk_minimum_fee": 0,
                  "slippage_hk": 0, "hk_dividend_contract": "timed_v1", "hk_corporate_actions": [ev],
                  "hk_unknown_cash_claim_value": "zero" if late else "gross", "hk_dividend_fx_observations": quotes,
                  "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2025-01-01", "2025-02-28")]}
        cases.append({"key": f"technical_{currency}_{'late_notice_zero' if late else 'known_payment_gross'}", "kind": "synthetic_integration",
                      "market": "HK", "config": config, "bridge": {"sources": fixture_sources}, "signal_path": str(signal)})
    for file, digest in read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/input_receipts.json").items():
        assert sha(file) == digest
        protected[file] = digest
    source_files = [ROOT / f for f in ["pyproject.toml", "agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/timed_dividends.py", "agent/backtest/engines/cash_rebalance_retry.py",
        "agent/backtest/engines/equity_profit_guard.py", "agent/backtest/engines/entry_feasibility.py", "agent/backtest/models.py",
        "agent/backtest/campaigns.py", "agent/backtest/metrics.py", "agent/backtest/loaders/local_loader.py",
        "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py", "agent/src/skills/strategy-dev-manager/SKILL.md",
        "agent/tests/test_timed_dividends.py"]]
    source_files += [HERE / name for name in ["common.py", "freeze.py", "run_native.py", "fixture_signal.py", "contract_plan.json"]]
    protocol = {"schema": "native-timed-dividends.v16", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
                "owner_version": "0.1.18", "owner_status": "local native cash-account extension, not upstream or brokerage certification",
                "rules": read(HERE / "contract_plan.json"), "cases": cases, "expected_native_runs": 20,
                "expected_legacy_replications": 16, "expected_technical_fixtures": 4, "financial_parity_files": parity_files,
                "source_hashes": {str(f): sha(f) for f in source_files}, "protected_hashes": protected,
                "input_hashes": {str(f): sha(f) for f in folder.iterdir() if f.is_file()},
                "all_new_artifacts_remain_disabled": True, "historical_corrected_performance": "UNKNOWN",
                "strategy_selection_or_independent_validation": False}
    save(HERE / "protocol.json", protocol)
    print({"legacy": 16, "technical": 4, "input_files": len(protocol["input_hashes"]), "protocol_sha256": sha(HERE / "protocol.json")})


if __name__ == "__main__":
    main()
