"""Register rejected study results through official research APIs, in isolation.

No engine, agent loop, broker, notification or network task is run. A fresh output
is mandatory. This records external-study evidence, never an official bench pass.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CANDIDATES = {
    "lean_ema15_30": {
        "id": "B0", "universe": "US ETF SPY; USD cash account",
        "thesis": "Test the original LEAN EMA15/30 entry/exit rule under the frozen local ETF account contract.",
        "signal": "EMA15/EMA30 with SMA seed, completed raw daily close; entry fast > slow * 1.00015, exit fast < slow; next-session open adaptation.",
        "entry": "When flat and the entry condition is true, submit the frozen cash-constrained integer-share target.",
        "exit": "When invested and fast < slow, target zero SPY; execution remains subject to fill constraints.",
        "size": "Nominal 100% SPY on entry; no daily rebalance while invested; no leverage.",
        "source": "https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Python/MovingAverageCrossAlgorithm.py",
    },
    "MTUM_vol15_63": {
        "id": "R1", "universe": "US ETF MTUM; USD cash account",
        "thesis": "Measure the return cost and drawdown benefit of a fixed unlevered 15% target-volatility overlay versus MTUM monthly.",
        "signal": "At actual NYSE month-end, annualize 63 prior raw close-to-close returns with sqrt(252), sample standard deviation; target min(1, 0.15 / volatility).",
        "entry": "Increase MTUM only toward the prior-close frozen monthly target, subject to cash and volume constraints.",
        "exit": "Reduce MTUM toward the frozen monthly target; no additional stop-loss or account shutdown rule.",
        "size": "Monthly min(1, 0.15 / realized volatility); zero volatility weight=1; missing inputs fail; integer shares, no leverage.",
        "source": None,
    },
}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def register(out):
    evidence = out / "evidence"
    evidence.mkdir()
    inputs = [HERE / "baseline.py", HERE / "baseline_protocol.json",
              HERE / "results_v1/summary.json", HERE / "results_v1/verification.json",
              HERE / "results_v1/run_receipt.json", HERE / "sell_fee_sensitivity_comparison.json",
              HERE / "sell_fee_sensitivity_protocol.json", Path(__file__)]
    hashes = {str(p): sha(p) for p in inputs}
    for p in inputs:
        shutil.copyfile(p, evidence / p.name)
    sensitivity_source = HERE / "results_sell_fee_sensitivity_v1/summary.json"
    hashes[str(sensitivity_source)] = sha(sensitivity_source)
    shutil.copyfile(sensitivity_source, evidence / "sell_fee_sensitivity_summary.json")
    sensitivity_accounts = json.loads((evidence / "sell_fee_sensitivity_summary.json").read_text())["accounts"]
    if len(sensitivity_accounts) != 32 or any(a["paper_admission"] for a in sensitivity_accounts):
        raise ValueError("Expected 32 non-admitted sensitivity accounts")
    summary = json.loads((evidence / "summary.json").read_text())
    accounts = summary["accounts"]
    if len(accounts) != 32 or any(a["paper_admission"] for a in accounts):
        raise ValueError("Expected exactly 32 non-admitted accounts")
    for name in CANDIDATES:
        rows = [a for a in accounts if a["name"] == name]
        sensitivity_rows = [a for a in sensitivity_accounts if a["name"] == name]
        if len(rows) != 4 or len(sensitivity_rows) != 4 or any(a["historical_screen_pass"] for a in rows + sensitivity_rows):
            raise ValueError(f"Expected four economically rejected accounts for {name}")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    runtime = out / "runtime"
    settings = {
        "VIBE_TRADING_HOME": str(runtime),
        "VIBE_TRADING_HYPOTHESES_PATH": str(runtime / "hypotheses.json"),
        "VIBE_TRADING_STRATEGY_STORE_DB_PATH": str(runtime / "strategy_store.db"),
        "VIBE_TRADING_ALLOWED_RUN_ROOTS": str(out),
        "VIBE_TRADING_ALLOWED_FILE_ROOTS": str(out),
        "VIBE_TRADING_DATA_CACHE": "false",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "XDG_CACHE_HOME": str(runtime / "cache"),
    }
    os.environ.update(settings)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "agent"))
    os.chdir(out)
    blocked = []
    probe = False

    def allowed(path):
        return isinstance(path, (str, bytes, os.PathLike)) and Path(os.fsdecode(path)).resolve().is_relative_to(out)

    def guard(event, args):
        if event.startswith("socket.") and event not in {"socket.__new__"}:
            known_probe = (event == "socket.bind" and len(args) > 1 and args[1] == ("::1", 0)
                           and any(f.filename.endswith("/urllib3/util/connection.py") and f.name == "_has_ipv6" for f in traceback.extract_stack(limit=12)))
            blocked.append({"event": event, "self_test": probe,
                            "classification": "blocked_dependency_ipv6_capability_probe" if known_probe else "blocked_socket_operation"})
            raise RuntimeError("Registration is offline; socket operation denied")
        if event in {"subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn"}:
            blocked.append({"event": event, "self_test": probe})
            raise RuntimeError("Registration cannot start subprocesses")
        targets = []
        if event == "open":
            path, mode, flags = args
            if isinstance(path, (str, bytes, os.PathLike)) and (any(x in (mode or "") for x in "wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)):
                targets = [path]
        elif event in {"os.mkdir", "os.remove", "os.rmdir", "os.chmod", "os.truncate"}:
            targets = [args[0]]
        elif event == "os.rename":
            targets = list(args[:2])
        elif event == "sqlite3.connect":
            targets = [args[0]]
        for path in targets:
            if not allowed(path):
                blocked.append({"event": event, "self_test": probe})
                raise RuntimeError("Registration write outside isolated output denied")

    sys.addaudithook(guard)
    # These audit events test the guards without opening a socket or writing a file.
    probe = True
    for event, args in [("socket.getaddrinfo", ("offline.invalid", 443, 0, 0, 0)),
                        ("open", (str(ROOT / "registration_forbidden_probe"), "w", os.O_WRONLY | os.O_CREAT))]:
        try:
            sys.audit(event, *args)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Isolation guard self-test failed")
    probe = False

    from src.tools.hypothesis_tool import CreateHypothesisTool, LinkBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.hypotheses import HypothesisRegistry, default_hypotheses_path
    from src.strategy_store._shared import get_store
    from src.config.paths import get_runtime_root

    store = get_store()
    if default_hypotheses_path().resolve() != runtime / "hypotheses.json" or store.db_path.resolve() != runtime / "strategy_store.db" or get_runtime_root().resolve() != runtime:
        raise AssertionError("Official storage did not resolve to isolated runtime")
    receipts = []

    def call(tool, **kwargs):
        properties = tool.parameters["properties"]
        if set(kwargs) - set(properties) or any(k not in kwargs for k in tool.parameters.get("required", [])):
            raise ValueError(f"Unexpected arguments for {tool.name}")
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "result": result})
        save(out / f"tool_receipt_{len(receipts):02d}.json", receipts[-1])
        if result.get("status") != "ok":
            raise RuntimeError(f"Official {tool.name} rejected registration: {result}")
        return result

    registered = []
    for name, definition in CANDIDATES.items():
        rows = [a for a in accounts if a["name"] == name]
        note = ("Retrospective external ETF-account study; economic screen rejected in both cost cases and both capital sizes. "
                "NOT APPROVED; paper_admission=false; orders_enabled=false; independent_oos_verified=false. "
                "Historical blocks have already been viewed. No official CryptoEngine or LEAN runtime executed; no official bench result created. "
                "The separate 32-account sell-fee sensitivity also rejects both candidates; no new candidate or approval. "
                f"Evidence summary SHA256={hashes[str(HERE / 'results_v1/summary.json')]}; see linked copied evidence for all 32 accounts and controls.")
        hyp = call(CreateHypothesisTool(), title=f"20261106 {definition['id']} rejected: {name}",
                   thesis=definition["thesis"], status="rejected", universe=definition["universe"],
                   signal_definition=definition["signal"], data_sources=["Frozen local ETF data; see baseline_protocol.json"],
                   invalidation_notes=note)["hypothesis"]
        hid = hyp["hypothesis_id"]
        arguments = dict(artifact_type="strategy", name=f"return_risk_20261106_v1_{name}", universe=definition["universe"],
                         signal_definition=definition["signal"], entry_rules=definition["entry"], exit_rules=definition["exit"],
                         position_sizing=definition["size"], hypothesis_id=hid, developer="Vibe-Trading local research adaptation",
                         model_version="return_risk_rd_20261106_v1", artifact_version=hashes[str(HERE / "baseline.py")],
                         validation_status="rejected", intended_use="Offline reproducibility and negative-result research evidence only; no paper or real trading approval.",
                         limitations=note)
        if definition["source"]:
            arguments["source_url"] = definition["source"]
        artifact = call(SdmRegisterTool(), **arguments)["artifact"]
        # The official link API accepts external study artifacts. Do not create a
        # run card claiming an official runner succeeded, or a successful bench.
        call(LinkBacktestTool(), hypothesis_id=hid, backtest_run_dir=str(evidence),
             metrics={"source_engine": "existing local ETF account research adapter", "accounts": rows,
                      "posthoc_sell_fee_sensitivity_accounts": [a for a in sensitivity_accounts if a["name"] == name]},
             validation={"economic_screen_pass": False, "paper_admission": False,
                         "official_engine_executed": False, "independent_oos_verified": False},
             notes=note)
        registered.append({"candidate": name, "hypothesis_id": hid, "artifact_id": artifact["id"],
                           "hypothesis_status": "rejected", "validation_status": artifact["validation_status"],
                           "artifact_status": artifact["status"], "paper_admission": False, "account_count": len(rows), "posthoc_sensitivity_account_count": 4})
    hypotheses = HypothesisRegistry().list()
    artifacts = list(store.list_artifacts())
    if len(hypotheses) != 2 or len(artifacts) != 2 or any(h.status != "rejected" for h in hypotheses):
        raise AssertionError("Official readback count/status mismatch")
    for artifact in artifacts:
        if artifact.validation_status.value != "rejected" or artifact.approver is not None or store.get_bench_history(artifact.id):
            raise AssertionError("Unexpected approval or bench history")
    if any(sha(p) != expected for p, expected in hashes.items()):
        raise AssertionError("Study inputs changed during registration")
    unexpected = [b for b in blocked if not b["self_test"] and b.get("classification") != "blocked_dependency_ipv6_capability_probe"]
    if unexpected:
        raise AssertionError(f"Unexpected isolation violations: {unexpected}")
    loaded_source = {str(Path(m.__file__).resolve()): sha(m.__file__)
                     for key, m in sorted(sys.modules.items())
                     if key.startswith("src.") and getattr(m, "__file__", None) and Path(m.__file__).suffix == ".py"}
    save(out / "readback.json", {"hypotheses": [h.to_dict() for h in hypotheses], "artifacts": [asdict(a) for a in artifacts]})
    save(out / "registration_receipt.json", {
        "status": "OFFICIAL_RESEARCH_REGISTRATION_COMPLETED_ISOLATED_REJECTED",
        "completed_at_utc": now(), "source_commit": commit,
        "python": sys.version, "command": sys.argv,
        "official_tools": ["CreateHypothesisTool", "SdmRegisterTool", "LinkBacktestTool"],
        "registered": registered, "input_sha256": hashes, "loaded_source_sha256": loaded_source,
        "storage_environment": settings, "network_attempts": unexpected,
        "guard_self_tests": [b for b in blocked if b["self_test"]],
        "blocked_dependency_probes": [b for b in blocked if not b["self_test"]],
        "all_socket_operations_denied": True, "outbound_connections": 0, "readback_verified": True,
        "bench_rows_created": 0, "official_engine_executed": False, "lean_runtime_executed": False,
        "web_runtime_modified": False, "paper_admission": False, "orders_enabled": False,
        "independent_oos_verified": False,
        "schema_note": "SDM artifact_status=created is the registration state; validation_status=rejected carries the economic decision. No approver/validator/approval date is invented.",
    })
    print(json.dumps({"status": "completed", "hypotheses": 2, "artifacts": 2, "bench_rows": 0,
                      "receipt": str(out / "registration_receipt.json")}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "official_registration_v2")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    try:
        register(out)
    except BaseException as exc:
        save(out / "failure.json", {"status": "FAILED", "at_utc": now(), "type": type(exc).__name__, "message": str(exc),
                                    "paper_admission": False, "orders_enabled": False})
        raise


if __name__ == "__main__":
    main()
