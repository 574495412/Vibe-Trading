"""Seal completed native batch and actual SQLite readback; no new economics."""
from datetime import datetime,timezone
import hashlib,sqlite3
from freeze import HERE,read,save,sha

def main():
    assert not(HERE/'evidence_manifest.json').exists()
    frozen=read(HERE/'implementation_freeze.json');result=read(HERE/'screen_results.json');audit=read(HERE/'independent_verification.json')
    assert result['actual_factor_analysis_calls']==36 and result['actual_Registry_errors']==0
    assert all(not s['conditional_account_admission']for s in result['states'].values())
    assert audit['IC_rows_checked']==2604 and audit['group_NAV_points_checked']==13020
    assert read(HERE/'input_peer_readback.json')['OHLC_exact']
    for path,h in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    database=HERE/'runtime/sdm/strategy_store.db'
    with sqlite3.connect(database)as db:
        before='\n'.join(db.iterdump())
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==3
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==3
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        checkpoint=db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone();after='\n'.join(db.iterdump())
        assert before==after and checkpoint[0]==0
    db.close();assert not any(p.name.endswith(('-wal','-shm'))for p in HERE.rglob('*')if p.is_file())
    save(HERE/'sqlite_storage_checkpoint.json',dict(logical_tables_exact=True,checkpoint=list(checkpoint),logical_dump_sha256=hashlib.sha256(before.encode()).hexdigest(),financial_reruns=0))
    save(HERE/'final_status.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),outcome='ALL3_REJECTED_FROZEN_PRIMARY_PREDICTIVE_GATE',
        existing_factors_reused=3,new_Registry_definitions=0,new_accepted_stock_alphas=0,native_factor_analysis_calls=36,
        primary_Registry_calls=621,prefix_Registry_recomputations=18,Registry_errors=0,native_accounts=0,actual_bench_rows=0,disabled_artifacts=3,
        tests_passed=82,original14financial_files_exact=True,independent_verification_complete=True,calendar_CAGR=None,max_drawdown=None,
        primary_nonoverlapping5session_observations=175,secondary_monthly_observations=42,new_source_HTTP_requests=1,
        new_financial_quote_news_or_action_requests=0,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    files={str(p.relative_to(HERE)):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and'__pycache__'not in p.parts
        and p.suffix!='.pyc'and p.name not in['evidence_manifest.json','seal_readback.json']}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        input_hashes=frozen['input_hashes'],source_and_owner_hashes=frozen['files'],excluded=['__pycache__','*.pyc','evidence_manifest.json','seal_readback.json']))
    for path,h in files.items():assert sha(HERE/path)==h,path
    save(HERE/'seal_readback.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),sealed_files=len(files),all_exact=True,manifest_sha256=sha(HERE/'evidence_manifest.json')))
    print('SEALED_BOUNDED_ALPHA101',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
