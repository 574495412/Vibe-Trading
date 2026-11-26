"""Seal actual native accounts and the rejected preregistered hypothesis."""

from datetime import datetime, timezone
import sqlite3
import subprocess

from common import HERE, ROOT, read, save, sha
from src.factors.registry import Registry


def main():
    path = HERE / "evidence_manifest.json"
    assert not path.exists(), "Preserve sealed evidence"
    result = read(HERE / "results.json")
    assert result["actual_initial_benches"] == len(result["accounts"]) == 6
    assert all(a["complete"] for a in result["accounts"])
    assert len(result["exact_original_controls"]) == 2
    assert not result["candidate_meets_frozen_research_gates"] and not result["goal_complete"]
    assert result["factor_analysis_calls"] == 15
    assert read(HERE/"native_field_audit.json")["native_score_field_cells_verified"] == 123426
    assert read(HERE/"causal_prefix_verification.json")["exact_values_and_unknown_masks"]
    prep = read(HERE/"runtime/inputs_recent/prepared.json")
    for name,digest in prep["source_and_input_hashes"].items():
        assert sha(name)==digest,name
    for name,digest in prep["markets"]["US"]["input_hashes"].items():
        assert sha(name)==digest,name
    assert len(Registry().list(zoo="core")) == 83
    database = HERE/"runtime/accounts_v1/strategy_store.db"
    with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as db:
        db.row_factory=sqlite3.Row
        benches=[dict(r) for r in db.execute("SELECT * FROM bench_history ORDER BY artifact_id")]
        statuses=[dict(r) for r in db.execute("SELECT id,type,status,disabled_at FROM artifacts ORDER BY id")]
        assert len(benches)==6 and all(r["bench_type"]=="initial" for r in benches)
        assert len(statuses)==7 and all(r["status"]=="disabled" and r["disabled_at"] for r in statuses)
    save(HERE/"final_native_readback.json",dict(benches=benches,artifacts=statuses))
    files=sorted(p for p in HERE.rglob("*") if p.is_file() and p!=path and "__pycache__" not in p.parts and "matplotlib" not in p.parts)
    hashes,cache={},{}
    for file in files:
        st=file.stat();key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
        if key not in cache:cache[key]=sha(file)
        hashes[str(file)]=cache[key]
    save(path,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=hashes,
        native_owner_hashes=read(HERE/"runtime/accounts_v1/batch_manifest.json")["source_hashes"],
        original_source_dependencies=read(HERE/"runtime/inputs/receipt.json")["dependencies"],
        prepared_dependencies=prep["source_and_input_hashes"],actual_native_accounts=6,
        actual_sqlite_initial_benches=6,isolated_research_artifacts_disabled=7,new_core_definitions=0,core_inventory=83,
        factor_analysis_calls=15,candidate_rejected=True,goal_complete=False,independent_oos=False,
        production_eligible=False,orders_submitted=0,services_changed=0,
        repository_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()))
    print("SEALED_AGREEMENT_REJECTION",len(files),"files;6nativeaccounts/benches;15diagnostics",flush=True)


if __name__ == "__main__":
    main()
