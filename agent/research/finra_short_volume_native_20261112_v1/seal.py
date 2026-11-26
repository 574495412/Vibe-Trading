"""Freeze completed source/factor/native-account rejection evidence."""

from datetime import datetime,timezone
import sqlite3
import subprocess
import tomllib

from common import HERE,ROOT,read,save,sha
from backtest.loaders.finra_flow_inputs import require_complete_flow_capture
from src.factors.registry import Registry


def main():
    destination=HERE/"evidence_manifest.json"
    assert not destination.exists(),"Preserve sealed study"
    capture=require_complete_flow_capture(HERE)
    assert capture["terminal"]["counts"]=={"admitted":877}
    result=read(HERE/"results.json")
    assert result["actual_initial_benches"]==len(result["accounts"])==6
    assert all(a["complete"] for a in result["accounts"])
    assert not result["candidate_meets_frozen_research_gates"] and not result["goal_complete"]
    assert len(result["exact_original_controls"])==2 and result["factor_analysis_calls"]==15
    assert read(HERE/"native_field_audit.json")["native_score_field_cells_verified"]==123426
    receipt=read(HERE/"runtime/inputs/receipt.json")
    assert receipt["scalar_daily_source_cell_checks"]==436590 and receipt["exact_future_truncation_and_mutation"]
    prep=read(HERE/"runtime/inputs_recent/prepared.json")
    for file,digest in prep["source_and_input_hashes"].items():
        assert sha(file)==digest,file
    for file,digest in prep["markets"]["US"]["input_hashes"].items():
        assert sha(file)==digest,file
    for file,digest in read(HERE/"report_label_correction.json")["financial_input_hashes"].items():
        assert sha(file)==digest,file
    registry=Registry()
    assert len(registry.list(zoo="core"))==84 and registry.health()["failed"]==0
    database=HERE/"runtime/accounts_v1/strategy_store.db"
    with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as db:
        db.row_factory=sqlite3.Row
        benches=[dict(r) for r in db.execute("SELECT * FROM bench_history ORDER BY artifact_id")]
        artifacts=[dict(r) for r in db.execute("SELECT id,type,status,disabled_at FROM artifacts ORDER BY id")]
        assert len(benches)==6 and all(r["bench_type"]=="initial" for r in benches)
        assert len(artifacts)==7 and all(r["status"]=="disabled" and r["disabled_at"] for r in artifacts)
    save(HERE/"final_native_readback.json",dict(benches=benches,artifacts=artifacts))
    save(HERE/"implementation_verification.json",dict(
        source_capture_complete=True,admitted_source_files=877,new_finra_volume_http_requests=875,reused_pilot_files=2,
        new_price_bar_requests=0,legacy_market_request_counter_correction="data_request_reconciliation.json",
        distinct_tests_passed=35,actual_factor_analysis_calls=15,actual_native_accounts=6,actual_sqlite_initial_benches=6,
        disabled_isolated_research_artifacts=7,new_core_research_definitions=1,core_inventory=84,
        total_target_cells=sum(a["target_cells_checked"] for a in result["accounts"]),
        max_nav_error=max(a["max_nav_error"] for a in result["accounts"]),
        max_cash_error=max(a["max_cash_error"] for a in result["accounts"]),
        old_benchmarks_and_failures_preserved=True,financial_parameters_not_retuned=True,
        independent_oos=False,production_eligible=False,goal_complete=False))
    files=sorted(p for p in HERE.rglob("*") if p.is_file() and p!=destination and "__pycache__" not in p.parts and "matplotlib" not in p.parts)
    cache={};digests={}
    for path in files:
        st=path.stat();key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
        if key not in cache:cache[key]=sha(path)
        digests[str(path)]=cache[key]
    with (ROOT/"pyproject.toml").open("rb") as stream:
        version=tomllib.load(stream)["project"]["version"]
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=digests,
        native_owner_hashes=read(HERE/"runtime/accounts_v1/batch_manifest.json")["source_hashes"],
        prepared_dependencies=prep["source_and_input_hashes"],source_dependencies=receipt["dependencies"],
        original_capture_protocol_pin=capture["process"]["protocol_sha256"],current_protocol_sha256=sha(HERE/"protocol.json"),
        identifier_only_metadata_correction_preserved=True,report_only_label_correction_preserved=True,
        new_core_definitions=1,current_core_inventory=84,actual_native_accounts=6,actual_initial_benches=6,
        candidate_rejected=True,goal_complete=False,independent_oos=False,production_eligible=False,
        orders_submitted=0,services_changed=0,local_project_version=version,local_extensions_explicit=True,
        repository_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()))
    print("SEALED_FINRA_REJECTION",len(files),"files;877sources/15diagnostics/6accounts",flush=True)


if __name__=="__main__":
    main()
