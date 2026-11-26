"""Freeze source corrections without changing any previous completed study."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import yaml

from common import HERE, ROOT, QUOTE, read, save, sha


def file_references(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from file_references(item)
    elif isinstance(value, list):
        for item in value:
            yield from file_references(item)
    elif isinstance(value, str) and value.startswith(str(ROOT / "agent/research") + "/"):
        path = Path(value)
        if path.is_file() and not path.is_relative_to(HERE):
            yield path


def main():
    assert not (HERE / "completion.json").exists(), "Never overwrite a completed stage"
    check = read(HERE / "verification.json")
    assert check["reviewed_events"] == 22 and check["original_selection_members_preserved"] == 505
    owners = HERE / "runtime/owners_final"
    owners.mkdir(exist_ok=False)
    records = []
    for relative in ("AGENTS.md", "pyproject.toml", "agent/backtest/loaders/sec_edgar_client.py",
        "agent/backtest/loaders/ticker_lineage_inputs.py", "agent/backtest/loaders/local_loader.py",
        "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/stock_successor.py",
        "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"):
        original = ROOT / relative
        archived = owners / (relative.replace("/", "__") + ".txt")
        shutil.copyfile(original, archived)
        records.append(dict(source=str(original), archive=str(archived), sha256=sha(archived)))
    save(owners / "manifest.json", dict(owners=records, capture_time=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        local_version="0.1.18", workspace_dirty=True,
        preflight_owners_are_the_protocol_versions=check["protocol_owner_resolution"]))
    previous = read(QUOTE / "completion.json")
    external = {QUOTE / "completion.json"}
    external.update(QUOTE / p for p in previous["sha256"])
    for path, digest in previous["external_immutable_references_sha256"].items():
        assert sha(path) == digest, path
        external.add(Path(path))
    for relative, digest in previous["sha256"].items():
        assert sha(QUOTE / relative) == digest, relative
    for path in HERE.rglob("*"):
        if path.suffix == ".json":
            external.update(file_references(read(path)))
        elif path.suffix in {".yaml", ".yml"}:
            external.update(file_references(yaml.safe_load(path.read_text())))
    native = HERE.parent / "us_one_to_one_successor_native_20261111_v1"
    native_seal = read(native / "completion.json")
    assert native_seal["actual_native_accounts"] == native_seal["actual_initial_benches"] == 24
    external.update(native / name for name in ("completion.json", "native_audit.json"))
    paths = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    digests = {str(p.relative_to(HERE)):sha(p) for p in paths}
    refs = {str(p):sha(p) for p in sorted(external)}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        original_members=505, reviewed_member_events=22, primary_completion_filings=21,
        same_share_aliases=3, additional_observed_dates=682, candidate_rows=496455,
        complete_structural_windows=461, remaining_quote_exception_symbols=44,
        full_strategy_universe_ready=False, factor_return_panel_ready=False,
        native_factor_analysis_calls=0, this_directory_native_accounts=0, this_directory_actual_benches=0,
        separate_native_accounting_calibration_accounts=24, separate_alpha_accounts=0,
        source_history_vintage_certified=False, production_eligible=False,
        orders_submitted=0, services_changed=0, credentials_copied_or_modified=False,
        commits_created=0, pushed=False, sha256=digests, external_immutable_references_sha256=refs))
    print("SEALED_TERMINAL_EVENTS", len(digests), "files", len(refs), "immutable references")


if __name__ == "__main__":
    main()
