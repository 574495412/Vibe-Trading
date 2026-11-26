"""Immutable checkpoint for this input increment; broader goal stays active."""
from pathlib import Path
import json
from prepare import HERE, STUDIES, read, freeze, sha


def main():
    evidence = read(HERE / "verification_v2.json")
    assert evidence["native_distribution_components_independently_reconciled"] == ["LB", "FBHS"]
    assert evidence["unresolved_non_cash_review_events"] == 17
    references = {}
    for name in ["source_references.json", "identity_source_references.json"]:
        references.update(read(HERE / name))
    prior = read(HERE / "prior_component_comparison.json")
    references[prior["prior_cases_path"]] = prior["prior_cases_sha256"]
    root = HERE.parents[2]
    owners = [root / "agent/backtest/loaders" / name for name in
        ["ticker_lineage_inputs.py", "equity_return_inputs.py", "local_loader.py", "sina_loader.py"]]
    owners += [root / "AGENTS.md", root / "agent/src/skills/factor-research/SKILL.md",
        root / "agent/src/skills/strategy-dev-manager/SKILL.md"]
    for path in owners:
        references[str(path)] = sha(path)
    for path, digest in references.items():
        assert sha(path) == digest, path
    files = {str(path.relative_to(HERE)):sha(path) for path in sorted(HERE.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and path.name != "completion.json"}
    freeze(HERE / "completion.json", dict(scope="Completed source inventory, identity crosswalk, native IR quote repair and conditional distribution-input reconciliation",
        checkpoint_complete=True, broader_goal_complete=False, full_strategy_universe_ready=False,
        head="915f2713e2d5476a26663c69f32c5a9a1d4bea64", files=files, immutable_references=references,
        evidence=evidence, native_strategy_accounts=0, factor_analysis_calls=0,
        orders_submitted=0, services_changed=0, production_eligible=False))
    print("SEALED", len(files), "files and", len(references), "referenced source/owner files; goal active")


if __name__ == "__main__":
    main()
