"""Run the pinned, unmodified Vibe engine through its official research stores.

Only local-data path selection and SignalEngine adaptation are custom. This is
an engine baseline, not a replacement for the existing forward paper accounts.
Usage: python run.py --output /absolute/new/output
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "bff6e7625fd479d78db81aa5fbf4f317f6bef416"
OLD = ROOT / "agent/research/crypto_factor_promotion_20261104/historical_execution_20261105_v1"
MODES = {
    "trend": "spot_trend_28d",
    "matched_gross": "matched_target_gross_equal_weight",
    "fixed80": "fixed_80_equal_weight",
}
LIMITS = [
    "Viewed historical data; no independent out-of-sample or future profitability claim.",
    "Official CryptoEngine is a perpetual-oriented engine, used as a long-only 1x zero-funding proxy on spot bars; not exchange spot execution.",
    "Same Sunday information and Wednesday execution dates, but official engine sizes at Wednesday open equity/price; old model freezes quantities using Sunday close equity/price.",
    "Official quantity rounding is 6 decimal places; old BTC/ETH steps are 0.00001/0.0001 with 5 USDT minimum and prior-volume 0.1% capacity.",
    "Official terminal forced liquidation includes actual modeled exit fees/slippage; old account retains positions and reports a separate exit-fee reserve.",
    "Official built-in equal-weight benchmark is a price reference, not the matched funded control; compare the three explicit costed runs instead.",
    "No original forward account, admission rule, source file or shared engine is changed.",
]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def clock():
    return datetime.now(timezone.utc).isoformat()


def protected_files():
    promotion = ROOT / "agent/research/cross_market_promotion_20261104"
    files = {p for p in promotion.rglob("*") if p.is_file() and (
        p.suffix == ".py" or p.name in {"policy.json", "engine.json", "validation_policy_v1.json", "benchmark_policy_v1.json", "collectors.json"}
        or "admissions" in p.parts or "events" in p.parts)}
    files.add(ROOT / "agent/src/tools/paper_trade/order_lifecycle.py")
    return {str(p): sha(p) for p in sorted(files)}


def check_protected(before):
    bad = [p for p, expected in before.items() if not Path(p).is_file() or sha(p) != expected]
    if bad:
        raise RuntimeError(f"Protected evidence changed: {bad}")
    return {"checked_files": len(before), "changed": [], "rule": "Immutable policies/code and existing event prefix; normal new observer events may be appended."}


def check_inputs(out):
    protocol = json.loads((out / "protocol.json").read_text())
    pairs = {**protocol["inputs"], **{str(out / p): h for p, h in protocol["copies"].items()}}
    if any(not Path(p).is_file() or sha(p) != expected for p, expected in pairs.items()):
        raise RuntimeError("Frozen input changed")


def validate_run(run, pd):
    seal = json.loads((run / "pre_execution_seal.json").read_text())
    if sha(run / "config.json") != seal["config"] or sha(run / "code/signal_engine.py") != seal["signal"]:
        raise RuntimeError("Run configuration or signal changed")
    card = json.loads((run / "run_card.json").read_text())
    if card["annualisation"]["bars_per_year"] != 365:
        raise ValueError("24/7 daily crypto requires official 365-bar annualisation")
    curve = pd.read_csv(run / "artifacts/equity.csv")
    dates = pd.DatetimeIndex(pd.to_datetime(curve["timestamp"]))
    expected = pd.date_range("2025-01-01", "2026-10-31", freq="D")
    if not dates.equals(expected):
        raise ValueError("Expected exactly 669 unique consecutive evaluation days")
    values = [1000.0] + [float(x) for x in curve["equity"]]
    if not all(math.isfinite(x) and x > 0 for x in values):
        raise ValueError("Nonfinite or nonpositive NAV")
    peak = 1000.0; dd = 0.0
    for value in values:
        peak = max(peak, value); dd = max(dd, 1 - value / peak)
    frame = pd.read_csv(run / "artifacts/metrics.csv")
    if len(frame) != 1:
        raise ValueError("Expected one official metric row")
    metric = frame.iloc[0].to_dict()
    for key, wanted in {"final_value": values[-1], "total_return": values[-1]/1000-1, "max_drawdown": -dd}.items():
        observed = float(metric[key])
        if not math.isfinite(observed) or not math.isclose(observed, wanted, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"Independent metric mismatch: {key}: {observed} != {wanted}")
    metric = {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in metric.items()}
    return metric, values[-1]/1000-1, dd, len(curve)


def snapshot(out):
    archive = out / "official-source.tar.gz"
    with archive.open("xb") as handle:
        subprocess.run(["git", "archive", "--format=tar.gz", COMMIT,
                        "agent/src", "agent/backtest", "requirements-lock.txt", "pyproject.toml", "LICENSE"],
                       cwd=ROOT, stdout=handle, check=True)
    dest = out / "official_source"
    dest.mkdir()
    with tarfile.open(archive) as bundle:
        for member in bundle.getmembers():
            if not (dest / member.name).resolve().is_relative_to(dest.resolve()) or member.issym() or member.islnk():
                raise ValueError("Unsafe source archive member")
        bundle.extractall(dest)
    hashes = {str(p.relative_to(dest)): sha(p) for p in sorted(dest.rglob("*")) if p.is_file()}
    save(out / "source_receipt.json", {"repository": "https://github.com/HKUDS/Vibe-Trading", "commit": COMMIT,
         "archive_sha256": sha(archive), "files": hashes, "unmodified_official_source": True})
    return dest


def prepare(out):
    before = protected_files()
    save(out / "protected_before.json", before)
    source = snapshot(out)
    (out / "inputs").mkdir()
    input_hashes = {}
    for symbol in ("BTCUSDT", "ETHUSDT"):
        original = OLD / "derived" / f"{symbol}.csv"
        copied = out / "inputs" / original.name
        shutil.copyfile(original, copied)
        assert sha(original) == sha(copied)
        input_hashes[str(original)] = sha(original)
    for name in MODES.values():
        path = OLD / "execution" / name / "summary.json"
        input_hashes[str(path)] = sha(path)
        shutil.copyfile(path, out / "inputs" / f"{name}_summary.json")
    shutil.copyfile(HERE / "signal_adapter.py", out / "inputs/signal_adapter.py")
    shutil.copyfile(Path(__file__), out / "inputs/run.py")
    save(out / "protocol.json", {"registered_at_utc": clock(), "purpose": "Adopt official research workflow; compare execution conventions, no new alpha search",
        "official_commit": COMMIT, "candidates": MODES, "capital": 1000, "window": ["2025-01-01", "2026-10-31"],
        "source_window": ["2024-12-01", "2026-10-31"], "commission_each_side": 0.002, "slippage_each_side": 0.0006,
        "leverage": 1, "funding_rate": 0, "limitations": LIMITS, "inputs": input_hashes,
        "local_code": {p.name: sha(p) for p in [HERE / "signal_adapter.py", Path(__file__)]},
        "acceptance": ["Unmodified pinned official engine", "Three official runs with hypothesis, SDM and bench links", "Signal and calendar equivalence", "Independent NAV metrics check", "Preserve existing paper evidence"],
        "copies": {str(p.relative_to(out)): sha(p) for p in sorted((out / "inputs").iterdir())},
        "economic_promotion": False, "real_orders_enabled": False})
    return source, before


def execute(out, source):
    runtime = out / "runtime"
    settings = {"VIBE_TRADING_HOME": str(runtime), "VIBE_TRADING_HYPOTHESES_PATH": str(runtime / "hypotheses.json"),
        "VIBE_TRADING_STRATEGY_STORE_DB_PATH": str(runtime / "strategy_store.db"),
        "VIBE_TRADING_ALLOWED_RUN_ROOTS": str(out), "VIBE_TRADING_ALLOWED_FILE_ROOTS": str(out),
        "VIBE_TRADING_DATA_CACHE": "false", "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "PYTHONDONTWRITEBYTECODE": "1"}
    os.environ.update(settings)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source / "agent"))
    os.chdir(source)
    blocked = []
    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            blocked.append(event)
            raise RuntimeError("Official baseline is offline; network access denied")
    sys.addaudithook(offline)
    import pandas as pd
    from backtest.loaders import local_loader
    from backtest.runner import main as official_main
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import _record_bench_if_declared
    from src.core.state import RunStateStore
    spec = importlib.util.spec_from_file_location("frozen_signal_adapter", out / "inputs/signal_adapter.py")
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    mapping = {"sources": [{"symbol": s, "type": "csv", "path": str(out / "inputs" / f"{s}.csv")} for s in ("BTCUSDT", "ETHUSDT")]}
    # JSON is valid YAML. Only redirect the official loader's configuration path.
    save(out / "data-bridge.json", mapping)
    local_loader._CONFIG_PATH = out / "data-bridge.json"
    rows = []
    for mode, old_name in MODES.items():
        check_inputs(out)
        receipts = {}
        def call(label, tool, **kwargs):
            value = json.loads(tool.execute(**kwargs))
            receipts[label] = value
            if value.get("status") != "ok":
                raise RuntimeError(f"{label}: {value}")
            return value
        hypothesis = call("create_hypothesis", CreateHypothesisTool(), title=f"Official baseline: {old_name}",
            thesis="Reproduce the frozen signal through the official engine and measure execution-contract differences; not an alpha discovery.",
            status="testing", universe="BTCUSDT ETHUSDT", data_sources=["local"],
            signal_definition="Sunday completed close / close 28 days earlier; Monday formation, Wednesday execution. " + mode,
            invalidation_notes="Retrospective engine baseline only. Original paper admissions and independent OOS remain unchanged.")
        hid = hypothesis["hypothesis"]["hypothesis_id"]
        generated = call("generate_backtest_config", GenerateBacktestConfigTool(), hypothesis_id=hid,
            start_date="2024-12-01", end_date="2026-10-31")
        run = Path(generated["run_dir"])
        call("scaffold_signal_engine", ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
        shutil.copyfile(run / "code/signal_engine.py", run / "code/official_scaffold.py.txt")
        text = (out / "inputs/signal_adapter.py").read_text()
        # Explicitly frozen mode; the adapter itself does no account arithmetic.
        marker = 'mode: str = "trend"'
        if text.count(marker) != 1:
            raise ValueError("Signal adapter default-mode contract changed")
        text = text.replace(marker, f'mode: str = "{mode}"')
        (run / "code/signal_engine.py").write_text(text)
        rule = {"trend": "0.4 per symbol with positive frozen 28-day return; else zero",
                "matched_gross": "Split the trend candidate total target equally between BTC and ETH",
                "fixed80": "Always target 0.4 BTC plus 0.4 ETH"}[mode]
        artifact = call("sdm_register", SdmRegisterTool(), artifact_type="strategy", name=f"official_baseline_{mode}",
            universe="BTCUSDT ETHUSDT", signal_definition=hypothesis["hypothesis"]["signal_definition"],
            entry_rules=rule, exit_rules="Weekly target reductions and official terminal liquidation", position_sizing=rule,
            signal_engine_path=str(run / "code/signal_engine.py"), hypothesis_id=hid,
            developer="Local SignalEngine adapter; HKUDS official engine", model_version="1", validation_status="in_validation",
            intended_use="Offline official-engine migration baseline", limitations="; ".join(LIMITS))
        # Official auto routing infers crypto annualisation from the symbols;
        # mandatory local: prefixes still forbid remote data fallback.
        config = {**generated["config"], "codes": ["local:BTCUSDT", "local:ETHUSDT"], "source": "auto", "engine": "daily",
            "initial_cash": 1000, "evaluation_start_date": "2025-01-01", "position_adjustment": "rebalance",
            "rebalance_mask": adapter.execution_rebalance_mask(), "leverage": 1.0, "funding_rate": 0.0,
            "maker_rate": 0.002, "taker_rate": 0.002, "slippage": 0.0006,
            "artifact_id": artifact["artifact"]["id"], "bench_type": "initial"}
        (run / "config.json").write_text(json.dumps(config, indent=2))
        save(run / "pre_execution_seal.json", {"config": sha(run / "config.json"), "signal": sha(run / "code/signal_engine.py"), "created_at_utc": clock()})
        (run / "logs").mkdir(exist_ok=True)
        try:
            with (run / "logs/official_runner.log").open("x") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                official_main(run)
            check_inputs(out)
            metric, net_return, dd, nav_rows = validate_run(run, pd)
            RunStateStore().mark_success(run)
            # Official recorder otherwise labels the warmup start as test start.
            bench_config = {**config, "start_date": config["evaluation_start_date"]}
            receipts["bench_record"] = _record_bench_if_declared(bench_config, run, success=True)
            if receipts["bench_record"]["status"] != "recorded":
                raise RuntimeError(f"SDM bench not recorded: {receipts['bench_record']}")
            call("link_autopilot_backtest", LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run),
                 notes="Metrics window 2025-01-01 to 2026-10-31; December warmup excluded. Official-engine retrospective baseline, not old-ledger equivalence or independent OOS.")
        except BaseException as exc:
            RunStateStore().mark_failure(run, str(exc))
            save(run / "workflow_receipts.json", receipts)
            raise
        save(run / "workflow_receipts.json", receipts)
        old = json.loads((out / "inputs" / f"{old_name}_summary.json").read_text())
        rows.append({"mode": mode, "run_dir": str(run), "hypothesis_id": hid, "artifact_id": artifact["artifact"]["id"],
            "official_metrics": metric, "independent_nav_return": net_return, "independent_nav_max_drawdown": dd,
            "nav_rows": nav_rows, "old_model_summary": old, "same_account_contract": False})
        print(f"Completed official {mode}: {nav_rows} daily NAVs", flush=True)
    save(out / "execution.json", {"accounts": rows, "network_attempts_blocked": blocked,
        "environment": {p: importlib.metadata.version(p) for p in ["pandas", "numpy", "pydantic", "PyYAML", "matplotlib"]}})
    if blocked:
        raise RuntimeError("Unexpected attempted network access; inspect execution receipt")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "results_v2")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    try:
        source, before = prepare(out)
        rows = execute(out, source)
        check_inputs(out)
        source_receipt = json.loads((out / "source_receipt.json").read_text())
        if any(sha(source / p) != h for p, h in source_receipt["files"].items()):
            raise RuntimeError("Pinned official source changed")
        save(out / "completion.json", {"status": "OFFICIAL_BASELINE_EXECUTED_REQUIRES_COMPARISON_REVIEW", "completed_at_utc": clock(),
            "official_commit": COMMIT, "official_accounts": len(rows), "protected": check_protected(before),
            "official_source_unchanged": True, "orders_enabled": False, "production_eligible": False,
            "independent_oos_verified": False, "limitations": LIMITS})
    except BaseException as exc:
        save(out / "failure.json", {"at_utc": clock(), "type": type(exc).__name__, "message": str(exc)})
        raise


if __name__ == "__main__":
    main()
