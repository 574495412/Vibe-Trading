"""Seal this input study, including runtime dependency owners and source lineage."""
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import ast
import hashlib
import shutil
import subprocess
import sys

import yaml

from common import HERE, ROOT, PRIOR, read, save, sha


def main():
    if (HERE / "completion.json").exists():
        raise FileExistsError("Do not overwrite a completed source study")
    review = read(HERE / "cohort_candidate_review.json")
    assert review["candidate_source_members"] == review["native_local_loader_frames"] == 505
    assert review["candidate_rows"] == 495773 and review["structurally_complete_windows"] == 458
    assert review["observed_additional_sessions"] == 1655 and review["new_native_accounts"] == 0
    assert "103 passed" in (HERE / "native_sina_tests_v2.log").read_text()
    assert read(HERE / "verification.json")["observed_fields_match_exact_frozen_source"]
    out = HERE / "runtime/owners_v1"
    owners = ["AGENTS.md", "pyproject.toml", "agent/backtest/loaders/sina_loader.py",
        "agent/backtest/loaders/sina_compressed.py", "agent/backtest/loaders/ticker_lineage_inputs.py",
        "agent/backtest/loaders/base.py", "agent/backtest/loaders/local_loader.py",
        "agent/tests/test_sina_compressed.py", "agent/tests/test_sina_loader.py", "agent/tests/test_fetch_sina_penalties.py",
        "agent/src/factors/zoo/core/momentum_252_21.py", "agent/src/factors/zoo/core/momentum_acceleration_231_21.py",
        "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]
    archives = []
    for relative in owners:
        source = ROOT / relative
        target = out / (relative.replace("/", "__") + ".txt")
        assert not target.exists()
        shutil.copyfile(source, target)
        archives.append(dict(source=str(source), archive=str(target), sha256=sha(target)))
    dependency = ROOT / ".venv/lib/python3.11/site-packages/akshare/stock/cons.py"
    license_file = ROOT / ".venv/lib/python3.11/site-packages/akshare-1.19.1.dist-info/licenses/LICENSE"
    shutil.copyfile(dependency, out / "akshare_1.19.1_cons.py.txt")
    shutil.copyfile(license_file, out / "AKShare_LICENSE.txt")
    decoder = None
    for node in ast.parse(dependency.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "zh_js_decode" for t in node.targets):
            decoder = ast.literal_eval(node.value)
    assert hashlib.sha256(decoder.encode()).hexdigest() == "a42a1b100f70c858666ba74d9855a34e5b2a584c45e987e08eeaedf8d70b7167"
    save(out / "manifest.json", dict(captured_at=datetime.now(timezone.utc).isoformat(), owners=archives,
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        local_version="0.1.18", workspace_dirty=True, python=sys.version,
        dependencies={n:version(n) for n in ("akshare", "mini-racer", "pandas", "numpy", "exchange-calendars")},
        decoder_sha256=hashlib.sha256(decoder.encode()).hexdigest(), decoder_library_file_sha256=sha(dependency),
        original_AKShare_license_retained=True, downloaded_script_evaluated=False))
    paths = {p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "completion.json"}
    external = {PRIOR / "completion.json", Path(read(HERE / "frozen_source_binding.json")["old_checkpoint_path"]),
        HERE.parent / "us_pre2021_universe_inputs_20261111_v1/members.json",
        HERE.parent / "broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json"}
    external.update(Path(p) for p in read(HERE / "frozen_source_binding.json")["source_files"])
    bridge = yaml.safe_load(Path(review["bridge_path"]).read_text())
    external.update(Path(r["path"]) for r in bridge["sources"])
    prior_files = read(PRIOR / "completion.json")["sha256"]
    # Seal the earlier immutable input chain as references, not copies. Mutable
    # current code is represented by the copied owner bytes above.
    external.update(PRIOR / p for p in prior_files)
    external.difference_update(paths)
    digests = {str(p.relative_to(HERE)):sha(p) for p in sorted(paths)}
    refs = {str(p):sha(p) for p in sorted(external)}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        full_strategy_universe_ready=False, factor_return_panel_ready=False,
        source_members=505, candidate_rows=495773, complete_structural_windows=458,
        additional_observed_sessions=1655, conditional_observed_bar_amendments=17,
        native_source_control_cases=5, tests="103 passed in 0.55s",
        native_factor_analysis_calls=0, new_native_accounts=0, actual_new_benches=0,
        source_history_vintage_certified=False, original_unit_assumptions_preserved=True,
        production_eligible=False, orders_submitted=0, services_changed=0,
        credentials_copied_or_modified=False, commits_created=0, pushed=False,
        sha256=digests, external_immutable_references_sha256=refs))
    assert all(sha(HERE / p) == digest for p,digest in digests.items())
    assert all(sha(p) == digest for p,digest in refs.items())
    print("SEALED_QUOTE_RECONCILIATION", len(digests), "files", len(refs), "immutable references", flush=True)


if __name__ == "__main__":
    main()
