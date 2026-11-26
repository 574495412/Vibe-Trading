"""Seal complete native factor evidence, retaining source/audit failures."""
from datetime import datetime,timezone
import hashlib,sqlite3
from freeze import HERE,read,save,sha

def main():
    assert not(HERE/'evidence_manifest.json').exists()
    frozen=read(HERE/'implementation_freeze.json');result=read(HERE/'screen_results.json');audit=read(HERE/'independent_verification.json')
    assert result['actual_factor_analysis_calls']==6 and not result['conditional_account_admission']
    assert audit['IC_cells_checked']==168 and audit['group_NAV_cells_checked']==840
    for path,h in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    database=HERE/'runtime/sdm/strategy_store.db';artifact=read(HERE/'runtime/sdm_registration.json')['artifact']['id']
    with sqlite3.connect(database)as db:
        before='\n'.join(db.iterdump())
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==1
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        checkpoint=db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone();after='\n'.join(db.iterdump())
        assert before==after and checkpoint[0]==0
    db.close()
    assert not any(p.name.endswith(('-wal','-shm'))for p in HERE.rglob('*')if p.is_file())
    save(HERE/'sqlite_storage_checkpoint.json',dict(logical_tables_exact=True,checkpoint=list(checkpoint),
        logical_dump_sha256=hashlib.sha256(before.encode()).hexdigest(),financial_reruns=0))
    save(HERE/'final_status.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),outcome='REJECTED_FROZEN_PREDICTIVE_GATE',
        source_variant='PinnedPythonIndRetBig',native_factor_analysis_calls=6,new_registry_definitions=1,
        new_accepted_stock_alphas=0,native_accounts=0,actual_bench_rows=0,artifact_status='disabled',
        calendar_CAGR=None,max_drawdown=None,tests_passed=49,original14financial_files_exact=True,
        independent_verification_complete=True,retained_strict_quote_binding_unknowns=544,
        new_financial_quote_news_or_action_requests=0,local_source_requests=8,successful_source_requests=7,
        classification_source_TLS_failure=1,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    files={str(p.relative_to(HERE)):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()
        and '__pycache__'not in p.parts and p.suffix!='.pyc'and p.name not in['evidence_manifest.json','seal_readback.json']}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        input_hashes=frozen['input_hashes'],source_and_owner_hashes=frozen['files'],
        excluded=['__pycache__','*.pyc','evidence_manifest.json','seal_readback.json']))
    for path,h in files.items():assert sha(HERE/path)==h,path
    save(HERE/'seal_readback.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),sealed_files=len(files),
        all_exact=True,manifest_sha256=sha(HERE/'evidence_manifest.json')))
    print('SEALED_INDUSTRY_LEADER',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
