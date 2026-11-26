"""Seal the frozen volume-momentum adaptation and retained numerical failure."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
    assert not (HERE/'evidence_manifest.json').exists();cache={};refs={}
    def sha(path):
        p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    def add(mapping):
        for p,h in mapping.items():assert sha(p)==h,p;refs[p]=h
    protocol=read(HERE/'protocol.json');r=read(HERE/'results.json');prep=read(HERE/'runtime/inputs_recent/prepared.json');out=HERE/'runtime/accounts_v1'
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes']);add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes']);add(read(out/'batch_manifest.json')['source_hashes'])
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8 and not r['failed_accounts']
    assert len(r['matched_baseline_checks'])==2 and r['isolated_artifacts_disabled']==10 and r['selected_new_candidate'] is None
    assert not any(a['meets_50_25'] for a in r['accounts']) and not any(p['passed'] for p in r['predictive_gates'])
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==10
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    assert '18 passed' in (HERE/'tests.log').read_text()
    receipts=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(receipts)==18 and all(a['result']['status']=='ok' for a in receipts)
    timing=read(HERE/'runtime/inputs_recent/timing_verification.json');assert timing['scalar_five_month_return_checks']==20499 and timing['future_prices_and_volumes_prefix_invariant'] and timing['truncated_history_prefix_invariant']
    parity=read(HERE/'numerical_rank_parity.json');assert all(c['characteristic_bins_exactly_equal'] for c in parity['checks']) and parity['no_financial_accounts_before_fix']
    assert read(HERE/'numerical_admission_correction.json')['before_factor_diagnostics_and_native_accounts']
    assert (HERE/'runtime/numerical_prefix_failure/prepare.log').exists()
    for a in read(HERE/'source_version_archives.json'):assert sha(a['archive'])==a['old_sha256']
    volume=read(HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json');add({volume['source_path']:volume['source_sha256']})
    paper=read(HERE/'paper_receipt.json');assert paper['status']==200;add({paper['path']:paper['sha256']})
    by={(a['policy'],a['cost']):a for a in r['accounts']}
    assert by['source_highvol','standard']['calendar_cagr']>by['mom_control','standard']['calendar_cagr']
    assert by['blend','standard']['calendar_cagr']<by['baseline','standard']['calendar_cagr']
    for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
    files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['evidence_manifest.json','seal.log']}
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,native_factor_analysis_calls=18,actual_native_accounts=8,actual_initial_bench_rows=8,exact_original_baseline_replicas=2,isolated_artifacts_disabled=10,targeted_tests_passed=18,scalar_formula_checks=20499,numerical_failure_and_correction_retained=True,corrected_characteristic_panels_exact_equal=True,raw_predictive_gate=False,all_new_candidates_failed_50_25=True,original_paper_portfolio_replication=False,original_tape_or_volume_capacity_certified=False,orders_submitted=0,services_changed=0,new_dividend_requests=0,new_market_requests=0,old_failures_preserved=True))
    print('SEALED_MOMVOL',len(files),'files',len(refs),'refs;8native benches;18diagnostics;all new candidates rejected;goal incomplete',flush=True)

if __name__=='__main__':main()
