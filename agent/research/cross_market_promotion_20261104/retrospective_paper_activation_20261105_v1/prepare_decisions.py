"""Prepare source-bound local-paper decisions after the explicit user amendment.

Writes new decision files but never publishes the live registry or changes an
account. External research files are copied byte-for-byte into local evidence;
the original-to-copy mapping makes their provenance inspectable.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

from research.cross_market_promotion_20261104.paper_admission import (
    ACCOUNTS, KNOWN_HISTORY_BASIS, checked_decision, digest,
)

OUT = Path(__file__).resolve().parent
CROSS = OUT.parent
REPO = CROSS.parents[2]
US = REPO / "agent/research/us_factor_promotion_20261104"
CRYPTO = REPO / "agent/research/crypto_factor_promotion_20261104"


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    with Path(path).open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def relative(path):
    return str(Path(path).relative_to(REPO))


def main():
    auth_path = OUT / "user_criterion_amendment.json"
    auth = read(auth_path)
    if auth["accepted"] is not True or auth["user_message_verbatim"] != "放宽标准":
        raise ValueError("Expected the recorded explicit user response")
    proposal_path = REPO / auth["proposal_path"]
    if digest(proposal_path) != auth["proposal_sha256"]:
        raise ValueError("Reviewed proposal changed")
    proposal = read(proposal_path)
    before = read(OUT / "registry_before.json")
    if read(CROSS / "admissions/registry.json") != before:
        raise ValueError("Admission registry changed since preparation")

    snapshots = OUT / "source_snapshots"
    snapshots.mkdir(exist_ok=False)
    (OUT / ".gitignore").write_text("source_snapshots/\n")
    inventory, bindings = {}, {"US": {}, "CRYPTO": {}}

    def bind(market, path, expected=None):
        path = Path(path).resolve()
        actual = digest(path)
        if expected is not None and actual != expected:
            raise ValueError(f"Frozen evidence changed: {path}")
        if str(path) in inventory:
            item = inventory[str(path)]
            if item["sha256"] != actual:
                raise ValueError("Source changed during preparation")
            bound = REPO / item["bound_path"]
        elif path.is_relative_to(REPO):
            bound = path
        else:
            bound = snapshots / (actual + "_" + path.name)
            if not bound.exists():
                shutil.copyfile(path, bound)
        if digest(bound) != actual:
            raise ValueError("Evidence snapshot differs from original")
        inventory[str(path)] = {"bound_path": relative(bound), "sha256": actual,
                                "bytes": path.stat().st_size, "copied": bound != path}
        bindings[market][relative(bound)] = actual

    roots = {"US": US / "historical_execution_20261105_v1",
             "CRYPTO": CRYPTO / "historical_execution_20261105_v1/execution"}
    verifiers = {"US": "persisted_verification_v2.json", "CRYPTO": "persisted_verification.json"}
    for market, root in roots.items():
        registration = read(root / "registration.json")
        verification = read(root / verifiers[market])
        if market == "US":
            if verification["status"] != "PASS_WITH_DECLARED_SCENARIO_LIMITS":
                raise ValueError("US accounting verification is incomplete")
            bind(market, root / "registration.json", verification["registration_sha256"])
        elif verification["all_consistent"] is not True:
            raise ValueError("Crypto accounting verification is incomplete")
        for path, expected in registration["sources"].items():
            bind(market, path, expected)
        for name in ["registration.json", verifiers[market], "summary.json", "decisions.json"]:
            bind(market, root / name)
        for account in verification["accounts"]:
            artifacts = (account["artifact_sha256"] if market == "US" else {
                "events_and_snapshot.json": account["saved_events_sha256"],
                "daily_curve.json": account["saved_curve_sha256"],
                "summary.json": account["saved_summary_sha256"]})
            for name, expected in artifacts.items():
                bind(market, root / account["strategy"] / name, expected)
        live = CROSS / "runtime/validation_accounts" / ACCOUNTS[market][0]
        controls = (["us_equal_gross_control_v1"] if market == "US" else
                    ["crypto_equal_gross_control_v1", "crypto_fixed80_control_v1"])
        for directory in [live] + [live.parent / name for name in controls]:
            for name in ("policy.json", "engine.json"):
                bind(market, directory / name)
        for path in [auth_path, proposal_path, Path(__file__), OUT / "test_receipt.json"]:
            bind(market, path)
        for name in ["collectors.json", "observer_supervisor.py", "crypto_deadline_pipeline.py",
                     "benchmark_policy_v1.json", "benchmark_accounts.py",
                     "deadline_pipeline_activation_v1/validation_receipt.json"]:
            bind(market, CROSS / name)

    # Bind the 49 exact-accession annual originals supporting the historical inputs.
    original_audit_path = roots["US"] / "original_filing_check_v2.json"
    original_audit = read(original_audit_path)
    bind("US", original_audit_path)
    originals = set()
    for item in original_audit["records"]:
        if item["status"] == "ORIGINAL_THREE_FIELDS_MATCH":
            bind("US", item["original_path"], item["original_sha256"])
            receipt = Path(item["original_path"] + ".receipt.json")
            bind("US", receipt, item["receipt_sha256"])
            originals.add(item["accession"])
    if len(originals) != 31:
        raise ValueError("Original annual-filing audit differs from reviewed coverage")
    completed = US / "historical_original_completion_20261105_v1"
    independent = read(completed / "verification_v2.json")
    completed_rows = {row["accession"]: row for row in independent["records"]}
    for path in sorted(completed.glob("batch_*.json")):
        bind("US", path)
        for item in read(path)["records"]:
            row = completed_rows[item["accession"]]
            if item["status"] != "ORIGINAL_FIELDS_MATCH":
                raise ValueError("Incomplete recovered filing")
            for prefix in ("original", "parent"):
                if item[prefix + "_sha256"] != row[prefix + "_sha256"]:
                    raise ValueError("Recovered original and independent verification differ")
                bind("US", item[prefix + "_path"], row[prefix + "_sha256"])
            originals.add(item["accession"])
    if len(originals) != 49 or independent["remaining_missing_originals"] != 0:
        raise ValueError("Incomplete combined original-filing coverage")
    for path in [completed / "verification_v2.json", completed / "validation_receipt.json",
                 completed / "source_layout_fix/after.json", US / "reviewed_amendments.py",
                 US / "reviewed_amendments_policy_v1.json", US / "original_filing_audit.py",
                 US / "historical_filing_parser.py", US / "reviewed_amendments_activation_v1/verification.json"]:
        bind("US", path)
    sensitivity = US / "merger_claim_sensitivity_20261105_v1"
    for path, expected in read(sensitivity / "registration.json")["sources"].items():
        bind("US", path, expected)
    sensitivity_proof = read(sensitivity / "persisted_verification.json")
    bind("US", sensitivity / "summary.json", sensitivity_proof["summary_sha256"])
    for path in [sensitivity / "registration.json", sensitivity / "persisted_verification.json"]:
        bind("US", path)
    for account in read(sensitivity / "summary.json")["accounts"]:
        for scenario in account["scenarios"]:
            bind("US", sensitivity / scenario["daily_curve"], scenario["daily_curve_sha256"])
    for name in ["capture.py", "observer.py", "factor_source_snapshot.py", "PROTOCOL_V002.md",
                 "registration_v002.json", "historical_execution_20261105_v1/github_package_receipt.json",
                 "historical_execution_20261105_v1/validation_receipt.json"]:
        bind("CRYPTO", CRYPTO / name)

    inventory_path = OUT / "evidence_inventory.json"
    write(inventory_path, {"verified_at_utc": datetime.now(timezone.utc).isoformat(),
                          "sources": inventory, "annual_originals_verified_by_bound_reports": len(originals),
                          "method": "Fresh SHA checks against original registrations and independent verification reports; byte-identical local snapshots of external research files. No new economic rerun or OOS claim."})
    for market in bindings:
        bindings[market][relative(inventory_path)] = digest(inventory_path)

    def requirement(basis, evidence):
        return {"satisfied_for_declared_scope": True, "basis": basis, "evidence": relative(evidence)}

    effective = datetime.now(timezone.utc).isoformat()
    staged = []
    names = {"US": "us_ark10_retrospective_paper_20261105_v1.json",
             "CRYPTO": "crypto_btceth28_retrospective_paper_20261105_v1.json"}
    for market in ("US", "CRYPTO"):
        scope = next(item for item in proposal["accounts"] if item["market"] == market)
        root = roots[market]
        is_us = market == "US"
        requirements = {
            "costed_evaluation": requirement(
                "User explicitly accepted known historical replay plus execution validation for local research paper only. "
                + ("939 sessions with 30bp/min1 USD fees and 10bp adverse open; gross merger claim remains nonspendable."
                   if is_us else "669 days with 20bp fees, 6bp adverse open and Monday-to-Wednesday delay."), root / "summary.json"),
            "independent_account": requirement(
                ("4704 native events, 853 fills and 1878 account-days independently restored/reconciled."
                 if is_us else "4710 native events, 307 fills, 2007 account-days and 95 paired targets independently reconciled."),
                root / verifiers[market]),
            "sources_and_actions": requirement(
                ("49 exact-accession annual originals and 147 fields verified; 13 unknown decision states retained. EXAS claim is not cash. Fixed-cohort, vintage and exhaustive-action limitations retained."
                 if is_us else "46 official monthly archives and SHA sidecars, 1400 coin-days reconciled with saved official REST. These are same-venue acquisition paths, not independent market samples."),
                completed / "verification_v2.json" if is_us else CRYPTO / "historical_execution_20261105_v1/data_quality.json"),
            "quantity_cost_cash_capacity": requirement(
                scope["costs"] + " Model assumptions are accepted for observation, not certified as venue execution.", root / "registration.json"),
            "economic_limitations": requirement(
                ("Full net model return48.52%, close drawdown40.50%, matched EW69.17%/33.57%; full merger-claim impairment31.30% full return and-2.51% in2026. No robust incremental alpha or future loss bound established."
                 if is_us else "Full net model return40.26%, close drawdown33.35%; matched target-gross EW39.56%. Weekday/ETH dependence and historical filter assumptions remain. No robust selection alpha proven."),
                sensitivity / "summary.json" if is_us else root / "summary.json"),
            "forward_operation": requirement(
                "Existing independent model account, control accounts, immutable sources and event chain continue under original schedules. No restart, cash reset, early target, forecast backfill or broker endpoint.",
                CROSS / "runtime/validation_accounts" / scope["account_id"] / "policy.json"),
        }
        if any(item["evidence"] not in bindings[market] for item in requirements.values()):
            raise ValueError("Review cites unbound evidence")
        decision = {"schema": "local-paper-economic-admission.v1", "market": market,
                    "account_id": scope["account_id"], "candidate": scope["candidate"],
                    "status": "PAPER_ADMITTED", "scope": "LOCAL_MODEL_PAPER_ONLY",
                    "effective_at_utc": effective, "admission_basis": KNOWN_HISTORY_BASIS,
                    "criterion_amendment": relative(auth_path),
                    "user_authorization": "Explicit user reply: 放宽标准; limited to the prepared local research-paper proposal.",
                    "historical_holdout_verified": False, "independent_oos_verified": False,
                    "prospective_profit_verified": False, "orders_enabled": False,
                    "broker_order_endpoints_enabled": False, "production_eligible": False,
                    "reviewer": "Codex applying the explicit user criterion amendment; not third-party certification",
                    "requirements": requirements,
                    "accepted_limitations": scope["limitations"] + [
                        "A local Mac observer must remain awake and connected; no guaranteed uptime or authenticated venue fills.",
                        "Historical stage labels and failed/unknown outcomes remain intact; this decision changes permission to observe, not evidence quality."],
                    "historical_model_metrics": {key: scope[key] for key in
                                                 ("history", "reference_cash", "model_net_return", "max_close_drawdown")},
                    "evidence_bindings": bindings[market]}
        path = CROSS / "admissions" / names[market]
        write(path, decision)
        staged.append({"market": market, "decision_file": path.name, "sha256": digest(path)})

    for original, item in inventory.items():
        if digest(original) != item["sha256"] or digest(REPO / item["bound_path"]) != item["sha256"]:
            raise ValueError("Evidence changed before publication")
    checked = [checked_decision(entry, root=CROSS, repo=REPO, now=datetime.now(timezone.utc))
               for entry in staged]
    proposed = {**before, "updated_at_utc": effective, "decisions": before["decisions"] + staged}
    write(OUT / "proposed_registry.json", proposed)
    write(OUT / "prepublication_check.json", {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(), "decisions": checked,
        "source_files_checked": len(inventory), "external_snapshot_files": sum(x["copied"] for x in inventory.values()),
        "external_snapshot_bytes": sum(x["bytes"] for x in inventory.values() if x["copied"]),
        "annual_originals": len(originals), "live_registry_changed": False, "orders_enabled": False})
    print(json.dumps({"staged_decisions": [{"market": row["account_id"], "bound_files": row["evidence_files_checked"]} for row in checked],
                      "verified_sources": len(inventory), "external_snapshots": sum(x["copied"] for x in inventory.values()),
                      "live_registry_changed": False}))


if __name__ == "__main__":
    main()
