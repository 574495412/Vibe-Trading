"""Reconcile a recorded first account after the audit-layer interruption."""
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save, sha
from audit_cash import audit_account


def main():
    batch=HERE/"runtime/hk_v1"
    assert "KeyError: 'replay_split'" in (HERE/"hk_v1.log").read_text()
    protocol=read(HERE/"protocol.json")
    original=HERE.parent/"hk_cashflow_inputs_native_20261111_v1/factor_protocol.json"
    assert sha(original)==protocol["factor_protocol_sha256"]
    rules=dict(protocol["cohorts"]["HK"],replay_split=read(original)["replay_split"])
    protocol["markets"]={"HK":rules}
    manifest=read(batch/"batch_manifest.json")
    for path,digest in manifest["source_hashes"].items():
        assert sha(batch/"owner_sources"/Path(path).relative_to(ROOT))==digest
    staged=Path(manifest["prepared"])/"prepared.json"
    assert sha(staged)==manifest["prepared_sha256"]
    prepared=read(staged)["markets"]["HK"]
    (account,)=read(batch/"accounts.json")
    assert account["key"]=="HK_monthly_baseline_standard_gross" and account["status"]=="ok"
    with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        db.row_factory=sqlite3.Row
        assert db.execute("select count(*) from bench_history").fetchone()[0]==1
        checked=audit_account(account,prepared,protocol,db)
    db.close()
    assert checked["complete"]
    save(batch/"recovered_account_audits.json",[checked])
    save(batch/"recovered_completion.json",dict(source_drift=False,attempts=1,tool_success=1,
         original_manifest_sha256=sha(batch/"batch_manifest.json"),audit_only_recovery=True,
         audit_replay_split=rules["replay_split"],interruption_log_sha256=sha(HERE/"hk_v1.log")))
    print("RECOVERED_HK",checked["key"],flush=True)


if __name__=="__main__":
    main()
