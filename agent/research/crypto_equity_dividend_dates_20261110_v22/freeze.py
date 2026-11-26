"""Predeclare four native date/account checks without investment selection."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists()
    assert read(HERE / "source_contract_validation.json")["remaining_source_contracts"] == 0
    protected = read(HERE / "initial_state.json")["protected_hashes"]
    for path, digest in protected.items():
        assert sha(path) == digest, path
    parent = next(r for r in read(HERE.parent / "crypto_equity_rank_buffer_20261110_v14/results.json")["accounts"] if r["key"] == "HK_full_off_standard_gross")
    run = Path(parent["run_dir"])
    baseline = read(run / "config.json")
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    folder = HERE / "runtime/inputs_v1"
    folder.mkdir(parents=True, exist_ok=False)
    paths = {}
    for symbol in ["0941.HK", "2800.HK"]:
        origin = next(s["path"] for s in sources if s["symbol"] == symbol)
        raw = pd.read_csv(origin, index_col=0, parse_dates=True)[["open", "high", "low", "close", "volume"]]
        assert raw.index.is_unique and raw.index.is_monotonic_increasing and raw.notna().all().all()
        output = raw.assign(allocation_weight=1.0)
        path = folder / (symbol + ".csv")
        output.to_csv(path, index_label="date")
        pd.testing.assert_frame_equal(pd.read_csv(path,index_col=0,parse_dates=True).drop(columns="allocation_weight"),raw)
        protected[origin] = sha(origin)
        paths[symbol] = str(path)
    signal = HERE / "fixture_signal.py"
    signal.write_text('class SignalEngine:\n    def generate(self, data_map):\n        return {s: f.allocation_weight for s, f in data_map.items()}\n')
    configs = {r["event_id"]: r["technical_config"] for r in read(HERE / "native_source_configs.json")}
    cases = []
    planned = [("CM_contractual_non_session_ex", "0941.HK:2023-09-04:dividend", "2023-08-29", "2023-08-30", "2023-09-27", True),
               ("CM_processing_session_control", "0941.HK:2023-09-04:dividend", "2023-08-29", "2023-08-30", "2023-09-27", True),
               ("CM_buy_on_first_ex_session_not_entitled", "0941.HK:2023-09-04:dividend", "2023-08-30", "2023-09-04", "2023-09-27", False),
               ("TraHK_resolved_publication_clock", "2800.HK:2025-04-29:dividend", "2025-04-25", "2025-04-28", "2025-06-03", True)]
    catalog = read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json")
    for key, identity, start, buy, end, entitled in planned:
        event = deepcopy(configs[identity])
        symbol = event["symbol"]
        if key == "CM_processing_session_control":
            event["date"] = "2023-09-04"
            event["source"] += "; Explicit diagnostic control: date replaced by first observed processing session; not an issuer revision"
        assert not [e for e in catalog if e["symbol"] == symbol and start <= e["date"] <= end and e["event_id"] != identity]
        config = {"codes": [symbol], "start_date": start, "end_date": end, "evaluation_start_date": buy,
             "source": "local", "interval": "1D", "initial_cash": 100000, "position_adjustment": "rebalance", "rebalance_mask": [buy], "leverage": 1,
             "hk_cash_account": True, "hk_require_explicit_lots": True, "hk_lot_sizes": {symbol: baseline["hk_lot_sizes"][symbol]},
             "hk_all_in_fee_bps": baseline["hk_all_in_fee_bps"], "hk_minimum_fee": baseline["hk_minimum_fee"], "slippage_hk": baseline["slippage_hk"],
             "equity_max_previous_volume_fraction": .001, "hk_dividend_contract": "timed_v1", "hk_corporate_actions": [event],
             "hk_unknown_cash_claim_value": "gross", "hk_dividend_fx_observations": [], "hk_settlement_dates": baseline["hk_settlement_dates"]}
        cases.append({"key": key, "kind": "date_contract_engineering", "market": "HK", "event_id": identity, "expected_entitlement": entitled,
             "config": config, "bridge": {"sources": [{"symbol": symbol, "type": "csv", "path": paths[symbol], "columns": {"allocation_weight": "allocation_weight"}}]}, "signal_path": str(signal)})
    owners = [ROOT / f for f in ["pyproject.toml", "agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py", "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/timed_dividends.py", "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
    source_files = [p for p in HERE.iterdir() if p.is_file() and p.suffix in {".py", ".json"}]
    source_files += [p for p in (HERE / "sources").rglob("*") if p.is_file()]
    save(HERE / "protocol.json", {"schema": "remaining-dividend-date-engineering.v22", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
         "owner_version": "0.1.18 local extensions, not upstream", "cases": cases, "expected_native_runs": 4,
         "source_hashes": {str(p): sha(p) for p in source_files + owners}, "input_hashes": {str(p): sha(p) for p in folder.iterdir()},
         "protected_hashes": protected, "financial_parity_files": [], "new_engine_test_run": False, "new_alpha_candidates": 0,
         "corrected_whole_universe_strategy_performance": "UNKNOWN", "all_artifacts_disabled": True})
    print({"frozen_engineering_cases": len(cases), "source_contracts": 176, "strategy_candidates": 0})


if __name__ == "__main__":
    main()
