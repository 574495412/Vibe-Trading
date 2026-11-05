"""Bind current admission evidence without changing policies, accounts or decisions."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


REPO = Path(__file__).resolve().parents[3]
CROSS = Path(__file__).resolve().parent
US = REPO / "agent/research/us_factor_promotion_20261104"
CRYPTO = REPO / "agent/research/crypto_factor_promotion_20261104"
HK = REPO / "research/hk_factor_promotion_20261104"


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def run(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    bindings = {}
    def bind(path, expected=None):
        path = Path(path).resolve()
        actual = sha(path)
        if expected is not None and actual != expected:
            raise ValueError(f"Frozen evidence changed: {path}")
        if str(path) in bindings and bindings[str(path)] != actual:
            raise ValueError(f"Evidence changed during review: {path}")
        bindings[str(path)] = actual
    windows = {
        "US": US / "historical_execution_20261105_v1",
        "HK": HK / "execution_scenario_2025_2026_20261105_v1",
        "CRYPTO": CRYPTO / "historical_execution_20261105_v1/execution",
    }
    verifiers = {"US": "persisted_verification_v2.json", "HK": "persisted_native_verification.json",
                 "CRYPTO": "persisted_verification.json"}
    evidence = {}
    for market, root in windows.items():
        registration = read(root / "registration.json")
        report = read(root / verifiers[market])
        if market == "US":
            if report["status"] != "PASS_WITH_DECLARED_SCENARIO_LIMITS":
                raise ValueError("US verification failed")
        elif report["all_consistent"] is not True:
            raise ValueError(f"{market} verification failed")
        for path, expected in registration["sources"].items():
            bind(path, expected)
        bind(root / "registration.json")
        bind(root / verifiers[market])
        bind(root / "summary.json")
        if market == "US":
            bind(root / "registration.json", report["registration_sha256"])
        accounts = []
        for account in report["accounts"]:
            sub = root / account["strategy"]
            if market == "US":
                artifacts = account["artifact_sha256"]
            else:
                prefix = "saved_" if market == "CRYPTO" else ""
                artifacts = {"events_and_snapshot.json": account[prefix + "events_sha256"],
                             "daily_curve.json": account[prefix + "curve_sha256"],
                             "summary.json": account[prefix + "summary_sha256"]}
            for name, expected in artifacts.items():
                bind(sub / name, expected)
            accounts.append({"strategy": account["strategy"],
                             "events_restored": account.get("events_restored", account.get("restored_events")),
                             "report": str(sub / "summary.json")})
        evidence[market] = {"directory": str(root), "registration": str(root / "registration.json"),
                            "verification": str(root / verifiers[market]), "accounts": accounts,
                            "qualification_scope": registration["evidence_type"]}
    policies = [CROSS / "validation_policy_v1.json", CROSS / "promotion_scope_review_20261105_v1.json",
                HK / "protocol.json", HK / "promotion_decision.json", US / "policy.json",
                CRYPTO / "PROTOCOL_V002.md", CRYPTO / "registration_v002.json"]
    supplements = [US / "historical_original_completion_20261105_v1/verification_v2.json",
                   US / "merger_claim_sensitivity_20261105_v1/persisted_verification.json",
                   HK / "execution_scenario_2025_2026_20261105_v1/input_quality.json"]
    for path in policies + supplements + [Path(__file__).resolve()]:
        bind(path)
    (output / "source_documents").mkdir()
    for i, path in enumerate(policies):
        shutil.copy2(path, output / "source_documents" / f"{i:02d}_{path.name}")
    shutil.copy2(HK / "README.md", output / "source_documents/HK_README_before_erratum.md")
    status = json.loads(subprocess.check_output([sys.executable, str(CROSS / "status.py")], text=True))
    write(output / "supervisor_observation.json", status)
    accounts = []
    for path in sorted((CROSS / "runtime/validation_accounts").glob("*/latest.json")):
        snapshot = read(path)["snapshot"]
        accounts.append({"account": path.parent.name, "event_head": snapshot["head"],
                         "fills": len(snapshot["fills"]), "orders": len(snapshot["orders"]),
                         "orders_enabled": snapshot["orders_enabled"], "promotion": snapshot["promotion"]})
    if len(accounts) != 7 or any(x["orders_enabled"] for x in accounts):
        raise ValueError("Unexpected current account inventory or real-order state")
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise ValueError(f"Input changed during review: {path}")
    write(output / "evidence_inventory.json", {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(), "sources": bindings,
        "verified_unique_files": len(bindings), "markets": evidence, "forward_accounts": accounts,
        "current_supervisor_pid": status["pid"], "current_supervisor_alive": status["matching_watch_process_alive"],
        "meaning": "Fresh byte identity of prior verification inputs/results plus current account state. Does not rerun economic tests or grant admission.",
        "orders_enabled": False, "promotion": "NOT_PROMOTED"})
    print(json.dumps({"output": str(output), "verified_unique_files": len(bindings), "accounts": len(accounts)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    run(parser.parse_args().output)
