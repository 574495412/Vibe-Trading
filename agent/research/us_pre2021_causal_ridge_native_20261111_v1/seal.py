"""Seal the evaluated family, including genuine incomplete native accounts."""
from pathlib import Path
import hashlib
import sqlite3
from common import HERE,ROOT,read,save


def main():
    assert not (HERE/'completion.json').exists()
    cache={}
    def digest(path):
        s=Path(path).stat();k=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if k not in cache:cache[k]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[k]
    refs={}
    def add(mapping):
        for p,h in mapping.items():assert digest(p)==h,p;refs[p]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');a=read(HERE/'implementation_amendment.json')
    assert r['native_attempts']==8 and r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==6
    assert len(r['failed_native_accounts'])==2 and all(x['return_evidence']=='UNKNOWN' for x in r['failed_native_accounts'])
    assert r['total_native_factor_analysis_calls']==18 and len(r['baseline_parity'])==4
    assert not r['frozen_joint_economic_gate_passed'] and not r['predictive_gate_passed']
    assert a['original_learner_sha256']==p['inputs']['learner']['sha256']
    assert a['all69month_scores_and_weights_exactly_equal_to_pre_fix'] and a['before_any_native_account']
    for name,v in p['inputs'].items():
        if name=='learner':add({a['original_learner_archive']:v['sha256']})
        else:add({v['path']:v['sha256']})
    add({str(HERE/'learner.py'):a['current_learner_sha256']})
    for cohort in ['early','later']:
        add(read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['source_and_input_hashes'])
        folder=HERE/'runtime'/f'accounts_{cohort}_v1'
        add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==7
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==(2 if cohort=='early' else 4)
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    held=read(HERE/'held_event_review.json')
    add({held['source_event_book']:held['source_event_book_sha256'],held['primary_source']:held['primary_sha256']})
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        refs[str(f)]=digest(f)
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(scope='Evaluation of one frozen causal-ridge family, not complete economic evidence for two failed TWTR accounts',
        checkpoint_complete=True,broader_goal_complete=False,files=files,immutable_references=refs,
        native_attempts=8,actual_successful_native_accounts=6,actual_initial_bench_rows=6,failed_unknown_return_accounts=2,
        all_planned_accounts_successful=False,historical_economic_evidence_complete=False,
        native_factor_analysis_calls=18,fitted_weight_months=57,fallback_months=12,targeted_tests_passed=4,
        exact_baseline_replicas=4,disabled_local_clones=14,candidate_rejected=True,
        predictive_gate_passed=False,frozen_joint_economic_gate_passed=False,independent_oos=False,production_eligible=False,
        new_market_data_requests=0,source_HTTP_requests=3,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;6 native benches,2 UNKNOWN failures,18 diagnostics;goal incomplete')


if __name__=='__main__':main()
