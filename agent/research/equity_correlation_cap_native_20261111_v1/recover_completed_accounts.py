"""Re-audit accounts that reached a recorded native bench before a disk interruption."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3

from audit_cash import audit_account
from common import HERE, ROOT, read, save, sha


def main():
    parser = ArgumentParser()
    parser.add_argument("batch", choices=("US_early_remaining_v1","US_recent_remaining_v1"))
    args = parser.parse_args()
    out = HERE/"runtime"/args.batch
    assert not (out/"completion.json").exists()
    log = HERE/f"{args.batch}.log"
    assert "No space left on device" in log.read_text()
    manifest = read(out/"batch_manifest.json")
    prepared_path = Path(manifest["prepared"])/"prepared.json"
    assert sha(prepared_path)==manifest["prepared_sha256"]
    prep = read(prepared_path)
    protocol = read(HERE/"protocol.json")
    cohort = prep["cohort"]
    protocol["markets"] = {"US":protocol["cohorts"][cohort]}
    item = prep["markets"]["US"]
    accounts = read(out/"accounts.json")
    assert len(accounts)==2 and all(r["status"]=="ok" for r in accounts)
    for file,digest in manifest["source_hashes"].items():
        assert sha(file)==digest==sha(out/"owner_sources"/Path(file).relative_to(ROOT))
    for file,digest in prep["source_and_input_hashes"].items():
        assert sha(file)==digest
    with sqlite3.connect((out/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        db.row_factory = sqlite3.Row
        benches = db.execute("select artifact_id,run_dir from bench_history").fetchall()
        assert {(b["artifact_id"],b["run_dir"]) for b in benches}=={(r["artifact_id"],r["run_dir"]) for r in accounts}
        audited = [audit_account(row,item,protocol,db) for row in accounts]
        artifacts = db.execute("select id,type,name,status from artifacts where type='strategy'").fetchall()
    missing = sorted(set(manifest["only_case"]) - {row["key"] for row in accounts})
    assert missing==[f"{cohort}_monthly_correlation_cap_stress_zero"]
    save(out/"recovered_account_audits.json",audited)
    save(out/"recovered_completion.json",dict(attempts=len(accounts),tool_success=len(audited),source_drift=False,
         original_manifest_sha256=sha(out/"batch_manifest.json"),interruption_log_sha256=sha(log),
         missing_case_keys=missing, observed_strategy_artifacts=[dict(r) for r in artifacts],
         completed_native_benches_preserved=True, orders_submitted=0, services_changed=0))
    print("RECOVERED", args.batch, len(audited), missing)


if __name__=="__main__":
    main()
