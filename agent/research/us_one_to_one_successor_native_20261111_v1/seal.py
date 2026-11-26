"""Archive the actual native owners and freeze account evidence once."""
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / "completion.json").exists(), "Never overwrite a sealed batch"
    audit = read(HERE / "native_audit.json")
    assert audit["actual_native_accounts"] == audit["actual_unique_initial_benches"] == 24
    assert len(audit["legacy_financial_parity_pairs"]) == 12
    assert "89 passed" in (HERE / "native_tests.log").read_text()
    protocol = read(HERE / "protocol.json")
    for item in protocol["source_owners_before"].values():
        assert sha(item["archive"]) == item["sha256"]
    prepared = read(HERE / "runtime/inputs_v1/prepared.json")
    owners = set(prepared["source_owner_sha256"])
    owners.update(str(ROOT / p) for p in (
        "AGENTS.md", "pyproject.toml", "agent/src/tools/backtest_tool.py", "agent/src/tools/hypothesis_tool.py",
        "agent/src/tools/autopilot_tool.py", "agent/src/tools/sdm_register_tool.py", "agent/src/tools/sdm_status_tool.py",
        "agent/src/skills/strategy-dev-manager/SKILL.md", "agent/src/skills/factor-research/SKILL.md",
        "agent/tests/test_stock_successor.py", "agent/tests/test_stock_merger_cil.py", "agent/tests/test_known_cash_merger.py"))
    out = HERE / "runtime/owners_after"
    out.mkdir(exist_ok=False)
    records = []
    for path in sorted(owners):
        source = Path(path)
        target = out / (str(source.relative_to(ROOT)).replace("/", "__") + ".txt")
        shutil.copyfile(source, target)
        records.append(dict(source=path, archive=str(target), sha256=sha(target)))
    save(out / "manifest.json", dict(owners=records, archived_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        local_version="0.1.18", workspace_dirty=True, python=sys.version,
        dependencies={n:version(n) for n in ("pandas", "numpy", "exchange-calendars")}))
    source = Path(protocol["source_study"])
    external = {source / "event_book.json"}
    captured = []
    for name in ("filings_v1", "successor_registration_v1"):
        receipt = source / f"runtime/{name}/receipts.json"
        external.add(receipt)
        captured.extend(read(receipt))
    for case in prepared["cases"].values():
        external.update(Path(p) for p in case["source_quote_paths"].values())
        for digest in (case["source_completion_sha256"], case["source_entitlement_sha256"]):
            matching = [r for r in captured if r.get("sha256") == digest]
            assert matching, digest
            for row in matching:
                assert sha(row["path"]) == digest
                external.add(Path(row["path"]))
                if row.get("text_path"):
                    external.add(Path(row["text_path"]))
    paths = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "completion.json")
    # The runtime completion receipt is evidence too, despite sharing its name.
    paths.append(HERE / "runtime/accounts_v1/completion.json")
    digests = {str(p.relative_to(HERE)):sha(p) for p in sorted(set(paths))}
    references = {str(p):sha(p) for p in sorted(external)}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        actual_native_accounts=24, actual_initial_benches=24, financial_parity_pairs=12,
        source_checked_entitlements=12, tests="89 passed in 0.69s", financial_reconciliation_pass=True,
        factor_analysis_calls=0, alpha_evidence=False, full_strategy_universe_ready=False,
        campaign_metrics_complete=False, production_eligible=False,
        orders_submitted=0, services_changed=0, credentials_copied_or_modified=False,
        commits_created=0, pushed=False, sha256=digests, external_immutable_references_sha256=references))
    print("SEALED_NATIVE_SUCCESSOR", len(digests), "files", len(references), "external inputs")


if __name__ == "__main__":
    main()
