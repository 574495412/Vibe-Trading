"""Freeze engineering comparisons before any v17 native account runs."""
from copy import deepcopy
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists()
    tests = read(HERE / "runtime/native_validation/test_receipt.json")
    assert tests["exit_code"] == 0
    old = HERE.parent / "crypto_equity_timed_dividends_20261110_v16"
    prior = read(old / "protocol.json")
    results = {r["key"]: r for r in read(old / "results.json")["accounts"]}
    assert len(results) == 20 and all(r["status"] == "ok" for r in results.values())
    folder = HERE / "runtime/inputs_v1"
    folder.mkdir(parents=True, exist_ok=False)
    protected, source_map, cases = dict(prior["protected_hashes"]), {}, []
    signal = HERE / "fixture_signal.py"
    assert not signal.exists()
    shutil.copyfile(old / "fixture_signal.py", signal)
    for origin, digest in prior["input_hashes"].items():
        assert sha(origin) == digest
        target = folder / Path(origin).name
        os.link(origin, target)
        source_map[origin] = str(target)
        protected[origin] = digest
    for original in prior["cases"]:
        case = deepcopy(original)
        row = results[case["key"]]
        run = Path(row["run_dir"])
        case["key"] = "v17_" + case["key"]
        for source in case["bridge"]["sources"]:
            source["path"] = source_map[source["path"]]
        if case["kind"] == "legacy_replication":
            case.update(parent_run_dir=str(run), signal_path=str(run / "code/signal_engine.py"))
        else:
            case["signal_path"] = str(signal)
            event = case["config"]["hk_corporate_actions"][0]
            if event["declared_currency"] == "USD":
                event["conversion_date"] = None
            elif event["declared_currency"] == "CNY":
                event["conversion_date"] = "2025-01-01"
        for path in [run / "config.json", run / "data_bridge.yaml", run / "code/signal_engine.py",
                     run / "state.json", run / "bench_readback.json",
                     *[run / "artifacts" / name for name in prior["financial_parity_files"]]]:
            protected[str(path)] = sha(path)
        cases.append(case)
    for name in ["protocol.json", "results.json", "validation.json", "README.md", "completion.json"]:
        file = old / name
        protected[str(file)] = sha(file)
    root_files = list(prior["source_hashes"])
    root_files = [Path(f) for f in root_files if Path(f).is_relative_to(ROOT / "agent") and not Path(f).is_relative_to(ROOT / "agent/research")]
    root_files.append(ROOT / "pyproject.toml")
    local_files = [HERE / name for name in ["common.py", "freeze_native.py", "run_native.py", "verify.py", "fixture_signal.py",
        "native_notice_probe.py", "bank_event_facts.json", "native_schema_probe_v1.json", "native_schema_probe_v2.json",
        "page_render_receipts.json", "native_bank_feature_reconciliation.json", "prior_native_source_receipt.json",
        "runtime/native_validation/test_receipt.json", "runtime/native_validation/tests.log",
        "runtime/native_validation_failed_v1/test_receipt.json", "runtime/native_validation_failed_v1/tests.log"]]
    protocol = {"schema": "source-driven-native-dividend-clocks.v17", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "owner_version": prior["owner_version"], "owner_status": prior["owner_status"],
        "rules": {"scope": "source-driven engineering correction, no new strategy or real-data return run",
                  "exact_fixing_day": "explicit null allowed; final publication still required",
                  "notice_dates": "independent evidence clocks, each usable strictly after known date",
                  "fixtures": "same synthetic money and known dates as v16; USD fixing null, CNY fixing before declaration evidence",
                  "source_data_status": "33 primary facts and 48 page QA do not establish FX availability, actual tax, or brokerage credit"},
        "cases": cases, "expected_native_runs": 20, "expected_legacy_replications": 16,
        "expected_technical_fixtures": 4, "financial_parity_files": prior["financial_parity_files"],
        "source_hashes": {str(f): sha(f) for f in root_files + local_files}, "protected_hashes": protected,
        "input_hashes": {str(f): sha(f) for f in folder.iterdir()},
        "all_new_artifacts_remain_disabled": True, "historical_corrected_performance": "UNKNOWN",
        "strategy_selection_or_independent_validation": False}
    save(HERE / "protocol.json", protocol)
    print({"cases": len(cases), "inputs": len(protocol["input_hashes"]), "protected": len(protected),
           "sha256": sha(HERE / "protocol.json")})


if __name__ == "__main__":
    main()
