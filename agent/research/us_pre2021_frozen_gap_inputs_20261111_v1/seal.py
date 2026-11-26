"""Freeze conditional input research and exact pre/post native owners once."""
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys
import yaml

from common import HERE, ROOT, STUDIES, read, save, sha


def references(value):
    if isinstance(value,dict):
        for k,v in value.items():
            yield from references(k)
            yield from references(v)
    elif isinstance(value,list):
        for v in value:yield from references(v)
    elif isinstance(value,str) and value.startswith(str(STUDIES)+"/"):
        p=Path(value)
        if p.is_file() and not p.is_relative_to(HERE):yield p


def main():
    assert not (HERE/"completion.json").exists(),"Never overwrite a sealed study"
    verified=read(HERE/"verification.json")
    assert verified["additional_observed_dates"]==2640 and verified["covered_initial_windows"]==497
    assert "83 passed" in (HERE/"native_quote_tests.log").read_text()
    owners=HERE/"runtime/owners_after"
    owners.mkdir(exist_ok=False)
    records=[]
    for relative in ("AGENTS.md","pyproject.toml","agent/backtest/loaders/yahoo_client.py",
        "agent/backtest/loaders/yahoo_loader.py","agent/backtest/loaders/base.py",
        "agent/backtest/loaders/local_loader.py","agent/backtest/loaders/ticker_lineage_inputs.py",
        "agent/backtest/loaders/_http.py","agent/backtest/loaders/sec_edgar_client.py",
        "agent/tests/test_yahoo_client.py","agent/tests/test_yahoo_loader.py","agent/tests/test_yahoo_provider_quote.py",
        "agent/src/skills/factor-research/SKILL.md","agent/src/skills/strategy-dev-manager/SKILL.md",
        "agent/research/broad_universe_source_audit_20261105_v1/link_covers.py"):
        source=ROOT/relative
        target=owners/(relative.replace("/","__")+".txt")
        shutil.copyfile(source,target)
        records.append(dict(source=str(source),archive=str(target),sha256=sha(target)))
    save(owners/"manifest.json",dict(owners=records,captured_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),local_version="0.1.18",
        workspace_dirty=True,python=sys.version,dependencies={n:version(n) for n in ("pandas","numpy","exchange-calendars","lxml")}))
    prior=STUDIES/"us_pre2021_terminal_events_20261111_v1"
    seal=read(prior/"completion.json")
    external={prior/"completion.json"}
    for p,digest in seal["sha256"].items():
        assert sha(prior/p)==digest,p
        external.add(prior/p)
    for p,digest in seal["external_immutable_references_sha256"].items():
        assert sha(p)==digest,p
        external.add(Path(p))
    for p in HERE.rglob("*"):
        if p.suffix==".json":external.update(references(read(p)))
        elif p.suffix in {".yaml",".yml"}:external.update(references(yaml.safe_load(p.read_text())))
    paths=sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    save(HERE/"completion.json",dict(stage_complete=True,broader_goal_complete=False,
        original_selection_members=505,actual_native_loader_frames=505,candidate_rows=499095,
        additional_observed_dates=2640,complete_structural_windows=463,remaining_quote_exceptions=42,
        initial_price_windows_available=497,initial_price_windows_unavailable=8,
        actual_window_checks=12120,covered_member_windows=11876,when_issued_observations_excluded=33,
        native_tests="83 passed in 0.67s",native_default_source_controls=5,
        native_factor_analysis_calls=0,actual_native_strategy_accounts=0,actual_new_benches=0,
        full_strategy_universe_ready=False,total_return_panel_ready=False,production_eligible=False,
        orders_submitted=0,services_changed=0,credentials_copied_or_modified=False,commits_created=0,pushed=False,
        sha256={str(p.relative_to(HERE)):sha(p) for p in paths},
        external_immutable_references_sha256={str(p):sha(p) for p in sorted(external)}))
    print("SEALED_FROZEN_GAP_INPUTS",len(paths),"files",len(external),"immutable references")


if __name__=="__main__":main()
