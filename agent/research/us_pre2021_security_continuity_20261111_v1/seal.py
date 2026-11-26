"""Freeze the completed input stage and explicit unresolved admission records."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

from capture_sources import HERE, read, save, sha

ROOT = HERE.parents[2]
OWNERS = ["AGENTS.md", "pyproject.toml", "agent/backtest/loaders/base.py",
          "agent/backtest/loaders/local_loader.py", "agent/backtest/loaders/sina_loader.py",
          "agent/backtest/loaders/longbridge.py", "agent/backtest/loaders/ticker_lineage_inputs.py",
          "agent/tests/test_ticker_lineage_inputs.py", "agent/src/skills/factor-research/SKILL.md",
          "agent/src/skills/strategy-dev-manager/SKILL.md"]


def file_references(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from file_references(k)
            yield from file_references(v)
    elif isinstance(value, list):
        for item in value:
            yield from file_references(item)
    elif isinstance(value, str) and value.startswith(str(ROOT) + "/"):
        path = Path(value)
        if path.suffix in {".json", ".csv", ".yaml", ".py", ".txt", ".html", ".pdf", ".jsonp", ".log", ".md", ".toml"} and path.is_file():
            yield path


def main():
    if (HERE / "completion.json").exists():
        raise FileExistsError("Do not overwrite a completed input stage")
    core, extra = read(HERE / "cohort_review.json"), read(HERE / "window_gap_review.json")
    old_alias, new_alias = read(HERE / "composed_alias_review.json"), read(HERE / "composed_alias_review_v2.json")
    assert core["source_symbols"] == core["native_local_loader_frames"] == 505
    assert core["source_rows"] == 494118 and core["native_local_loader_rows"] == 494101
    assert core["invalid_ohlc_rows"] == 17 and not core["full_strategy_universe_ready"]
    assert len(new_alias["relations"]) == 5 and new_alias["complete_quote_rows"] == 5040
    assert all(a["sha256"] == b["sha256"] for a, b in zip(old_alias["relations"], new_alias["relations"]))
    assert "58 passed" in (HERE / "native_loader_tests_v2.log").read_text()
    profiles = read(core["profiles_path"])
    comparisons = {r["symbol"]: r for r in read(extra["comparisons_path"])}
    gaps = []
    for row in profiles:
        if not row["complete_structural_quote_window"]:
            gaps.append(dict(symbol=row["symbol"], primary_source_path=row["path"], primary_sha256=row["sha256"],
                missing_prefix=row["missing_prefix"], missing_tail=row["missing_tail"], missing_interior=row["missing_interior"],
                invalid_ohlc_dates=row["invalid_ohlc_dates"], alternate_source_review=comparisons.get(row["symbol"]),
                all_sessions_assumed_tradable=False, source_gap_reason="UNCLASSIFIED pending legal/source review"))
    save(HERE / "NEXT_DATA_GAPS.json", dict(dataset_scope=core["anchor"], source_profiles=core["profiles_path"],
        known_incomplete_or_invalid_primary_symbols=len(gaps), primary_quote_exceptions=gaps,
        all_505_require_full_identity_and_corporate_action_admission_review=True,
        named_priorities=["VIAC: 12 invalid bars and later ticker succession, no invented prices",
            "CBOE: four interior source gaps; alternate frame still has a missing session",
            "BKR, EVRG, GRMN and other source resets: issuer identity and quote-unit continuity",
            "23 early-ending source histories: legal termination, same-share successor or provider gap",
            "Nominal price panel: split/dividend/merger/spin-off contracts before factor returns"],
        full_strategy_ready=False, native_return_evidence="NOT RUN FOR THIS INPUT STAGE"))
    out = HERE / "runtime/owners_v1"
    owners = []
    for relative in OWNERS:
        source = ROOT / relative
        target = out / (relative.replace("/", "__") + ".txt")
        if target.exists():
            raise FileExistsError(target)
        shutil.copyfile(source, target)
        owners.append(dict(source=str(source), archive=str(target), sha256=sha(target)))
    assert new_alias["native_adapter_sha256"] == sha(ROOT / "agent/backtest/loaders/ticker_lineage_inputs.py")
    assert old_alias["native_adapter_sha256"] == sha(out / "ticker_lineage_inputs_initial.py.txt")
    save(out / "manifest.json", dict(captured_at=datetime.now(timezone.utc).isoformat(), owners=owners,
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        workspace_is_dirty=True, local_version="0.1.18",
        initial_adapter_recovered_by_exact_previously_recorded_hash=True,
        recovery_is_not_independent_historical_execution_clock=True))
    files = {p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "completion.json"}
    references = set()
    for path in files:
        if path.suffix == ".json":
            references.update(file_references(read(path)))
    references.difference_update(files)
    # Keep external references as hashes in place, never copy unrelated source
    # archives or quote credentials. Own code is copied above for reproducibility.
    digests = {str(p.relative_to(HERE)): sha(p) for p in sorted(files)}
    external = {str(p): sha(p) for p in sorted(references)}
    save(HERE / "completion.json", dict(stage_complete=True, stage="historical quote and same-share lineage inputs",
        broader_goal_complete=False, full_strategy_universe_ready=False,
        native_factor_analysis_calls=0, new_native_accounts=0, actual_new_benches=0,
        source_symbols=505, native_loader_source_rows=494118, native_loader_kept_rows=494101,
        native_lineage_relations=5, complete_structural_primary_windows=451,
        alternate_frames=24, additional_alternate_observed_sessions=5488,
        alternate_complete_structural_windows=5, tests="58 passed in 2.77s",
        production_eligible=False, orders_submitted=0, services_changed=0,
        credentials_copied_or_modified=False, commits_created=0, pushed=False,
        source_vintage="current captures of historical records, not historical provider snapshots",
        sha256=digests, external_references_sha256=external))
    assert all(sha(HERE / name) == digest for name, digest in digests.items())
    assert all(sha(name) == digest for name, digest in external.items())
    print("SEALED_CONTINUITY_INPUTS", len(digests), "files", len(external), "external references", flush=True)


if __name__ == "__main__":
    main()
