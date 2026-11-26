"""Verify the literal daily-news-source falsification and actual native benches."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
    assert not (HERE/'evidence_manifest.json').exists()
    cache={}
    def sha(path):
        p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    refs={}
    def add(mapping):
        for p,h in mapping.items():assert sha(p)==h,p;refs[p]=h
    protocol=read(HERE/'protocol.json');results=read(HERE/'results.json');prep=read(HERE/'runtime/inputs_recent/prepared.json');out=HERE/'runtime/accounts_v1'
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes']);add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes']);add(read(out/'batch_manifest.json')['source_hashes'])
    assert sha(HERE/'prepare.py')==read(HERE/'prepare_freeze.json')['prepare_sha256']
    assert results['native_attempts']==results['actual_successful_native_accounts']==results['actual_initial_bench_rows']==8
    assert len(results['matched_baseline_checks'])==2 and not results['failed_accounts'] and results['isolated_artifacts_disabled']==10
    assert results['selected_new_candidate'] is None and not any(a['meets_50_25'] for a in results['accounts'])
    assert not any(a['passed'] for a in results['predictive_gates'])
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        assert db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==10
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    assert '19 passed' in (HERE/'tests.log').read_text()
    factor=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(factor)==18 and all(r['result']['status']=='ok' for r in factor)
    capture=read(HERE/'capture_completion.json');assert capture['status']=='terminal' and capture['attempts']==42 and capture['successful']==41
    unknown=[r for r in capture['rows'] if r['status']!='ok'];assert len(unknown)==1 and unknown[0]['source_day']=='2025-06-29' and unknown[0]['http_status']==404
    assert sum(r['rows'] for r in capture['rows'])==4047226 and sum(r.get('audit',{}).get('single_name_namesets',0) for r in capture['rows'])==44470
    for r in capture['rows']:
        if r['status']=='ok':
            for name,key in [('archive_path','archive_sha256'),('feature_path','feature_sha256'),('selected_path','selected_sha256')]:add({r[name]:r[key]})
    # Shared normalization/HTTP owners also match their pre-existing admission
    # checkpoint,not just a hash collected after this new experiment.
    previous=read(HERE.parent/'company_news_day_native_20261112_v1/evidence_manifest.json')['dependencies']
    for p in ['agent/backtest/loaders/gdelt_news.py','agent/backtest/loaders/_http.py']:add({str(ROOT/p):previous[str(ROOT/p)]})
    for receipt in read(HERE/'document_receipts.json'):add({receipt['path']:receipt['sha256']})
    for archived in read(HERE/'source_version_archives.json'):assert sha(archived['archive_path'])==archived['original_sha256']
    path_check=read(HERE/'cost_path_reconciliation.json');assert path_check['stress_fees']>path_check['standard_fees'] and path_check['first_different_target']=='2023-09-01'
    assert path_check['first_recorded_fill_quantity_difference']['symbol']=='LVS.US' and path_check['independent_cash_and_target_audits_passed']
    for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/event-driven/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
    files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['evidence_manifest.json','seal.log']}
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,native_factor_analysis_calls=18,actual_native_accounts=8,actual_initial_bench_rows=8,exact_original_baseline_replicas=2,disabled_isolated_artifacts=10,tests_passed=19,source_snapshots_expected=42,source_snapshots_accepted=41,unknown_source_snapshots=1,unique_raw_source_nameset_rows=4047226,selected_single_name_rows=44470,raw_predictive_gate=False,all_new_economic_candidates_rejected=True,source_relevance_and_first_seen_certified=False,old_failure_records_preserved=True,orders_submitted=0,services_changed=0,new_dividend_requests=0))
    print('SEALED_DAILY_NEWS',len(files),'files',len(refs),'refs;18diagnostics;8native benches;all new candidates rejected;goal incomplete',flush=True)

if __name__=='__main__':main()
