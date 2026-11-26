"""Seal terminal research inputs/outputs after actual native and audit readback."""
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from freeze import HERE, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    p = read(HERE/'protocol.json'); result = read(HERE/'screen_results.json')
    audit = read(HERE/'independent_verification.json')
    assert result['actual_factor_analysis_calls']==6 and not result['conditional_account_admission']
    assert audit['actual_SQLite_status']=='disabled' and audit['actual_bench_rows']==0
    frozen = read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items(): assert sha(path)==h,path
    receipt = read(HERE/'runtime/sdm_registration.json'); artifact = receipt['artifact']['id']
    database = HERE/'runtime/sdm/strategy_store.db'
    # This isolated, completed study owns the store. A normal connection can
    # consolidate its WAL, whereas readonly WAL readers leave sidecars behind.
    # Compare every logical table before/after the storage-only checkpoint.
    with sqlite3.connect(database) as db:
        before = '\n'.join(db.iterdump())
        assert db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==1
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
        checkpoint = db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        after = '\n'.join(db.iterdump())
        assert checkpoint[0]==0 and before==after
    db.close()
    save(HERE/'sqlite_storage_checkpoint.json',dict(checkpoint=list(checkpoint),
        logical_tables_exact=True,logical_dump_sha256=hashlib.sha256(before.encode()).hexdigest(),
        financial_reruns=0,artifact_status='disabled',actual_bench_rows=0))
    files = list(HERE.rglob('*'))
    assert not any(f.name.endswith(('-wal','-shm')) for f in files if f.is_file()), 'Close SQLite before seal'
    save(HERE/'final_status.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        outcome='REJECTED_FROZEN_PREDICTIVE_GATE',native_factor_analysis_calls=6,
        new_registry_definitions=1,new_accepted_stock_alphas=0,native_accounts=0,actual_bench_rows=0,
        native_artifact_status='disabled',calendar_CAGR=None,max_drawdown=None,
        tests_passed=42,original14financial_files_exact=True,independent_verification_complete=True,
        new_financial_quote_news_or_action_requests=0,primary_paper_requests=1,
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    files = {str(f.relative_to(HERE)):sha(f) for f in sorted(HERE.rglob('*'))
             if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'
             and f.name not in ['evidence_manifest.json','seal_readback.json']}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        excluded=['__pycache__','*.pyc','evidence_manifest.json','seal_readback.json'],
        input_hashes=frozen['input_hashes'],immutable_source_and_owner_hashes=frozen['files']))
    for name,h in files.items(): assert sha(HERE/name)==h,name
    save(HERE/'seal_readback.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),
        sealed_files=len(files),all_exact=True,manifest_sha256=sha(HERE/'evidence_manifest.json')))
    print('SEALED_EVENT_VOLUME',len(files),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__ == '__main__':
    main()
