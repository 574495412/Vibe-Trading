"""Seal actual native input evidence, conditional models and retained failures."""
from datetime import datetime,timezone
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import yaml

from common import HERE,ROOT,STUDIES,read,save,sha


def refs(value):
    if isinstance(value,dict):
        for k,v in value.items():yield from refs(k);yield from refs(v)
    elif isinstance(value,list):
        for v in value:yield from refs(v)
    elif isinstance(value,str) and value.startswith(str(STUDIES)+"/"):
        p=Path(value)
        if p.is_file() and not p.is_relative_to(HERE):yield p


def main():
    assert not (HERE/"completion.json").exists(),"Never overwrite completed evidence"
    assert "64 passed" in (HERE/"native_tests_v3.log").read_text()
    audit=read(HERE/"verification.json")
    assert audit["candidate_rows"]==500244 and audit["initial_observation_windows"]==500
    assert read(HERE/"primary_price_and_legacy_feature_review.json")["all_five_legacy_boundaries_match_conditional_stock_entitlement_model"]
    out=HERE/"runtime/owners_after";out.mkdir(exist_ok=False)
    owners=[]
    for relative in ("AGENTS.md","pyproject.toml","agent/backtest/loaders/equity_return_inputs.py",
        "agent/backtest/loaders/equity_return_inputs.md","agent/backtest/loaders/ticker_lineage_inputs.py",
        "agent/backtest/loaders/sina_loader.py","agent/backtest/loaders/local_loader.py","agent/backtest/loaders/base.py",
        "agent/backtest/loaders/sec_edgar_client.py","agent/backtest/dividend_features.py",
        "agent/src/factors/registry.py","agent/src/factors/zoo/core/momentum_252_21.py",
        "agent/src/skills/factor-research/SKILL.md","agent/src/skills/strategy-dev-manager/SKILL.md",
        "agent/tests/test_equity_return_inputs.py","agent/tests/test_ticker_lineage_inputs.py","agent/tests/test_dividend_features.py"):
        source=ROOT/relative;archive=out/(relative.replace("/","__")+".txt");shutil.copyfile(source,archive)
        owners.append(dict(source=str(source),archive=str(archive),sha256=sha(archive)))
    save(out/"manifest.json",dict(owners=owners,captured_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),local_version="0.1.18",workspace_dirty=True,
        dependencies={n:version(n) for n in ("pandas","numpy","exchange-calendars","pyarrow")}))
    prior=STUDIES/"us_pre2021_frozen_gap_inputs_20261111_v1"
    old=read(prior/"completion.json")
    external={prior/"completion.json"}
    for path,digest in old["sha256"].items():
        assert sha(prior/path)==digest,path
        external.add(prior/path)
    for path,digest in old["external_immutable_references_sha256"].items():
        assert sha(path)==digest,path
        external.add(Path(path))
    for path in HERE.rglob("*"):
        if path.suffix==".json":external.update(refs(read(path)))
        elif path.suffix in {".yaml",".yml"}:external.update(refs(yaml.safe_load(path.read_text())))
    for row in read(HERE/"protocol.json")["owner_sources_before"].values():assert sha(row["archive"])==row["sha256"]
    files=sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    save(HERE/"completion.json",dict(stage_complete=True,broader_goal_complete=False,
        original_members=505,native_loader_frames=505,candidate_rows=500244,additional_observed_dates=1149,
        complete_structural_windows=466,initial_price_observation_windows=500,remaining_quote_exceptions=39,
        native_complete_component_matrix_cases=10,strict_cash_unknown_cases=5,publisher_zero_conditional_cases=5,
        legacy_event_boundary_compatibility_checks=5,source_full_release_exact_labels=482,
        tests="64 passed in 0.78s",factor_analysis_calls=0,actual_native_strategy_accounts=0,actual_new_benches=0,
        total_return_panel_ready=False,account_actions_resolved=False,factor_identity_window_rules_complete=False,
        production_eligible=False,orders_submitted=0,services_changed=0,credentials_copied_or_modified=False,
        commits_created=0,pushed=False,
        sha256={str(p.relative_to(HERE)):sha(p) for p in files},
        external_immutable_references_sha256={str(p):sha(p) for p in sorted(external)}))
    print("SEALED_COMPLEX_RETURN_INPUTS",len(files),"files",len(external),"immutable references")


if __name__=="__main__":main()
