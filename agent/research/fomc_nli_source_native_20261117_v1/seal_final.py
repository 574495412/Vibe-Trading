"""Seal input rejection without inventing funded or factor evidence."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    for frozen in ['inference_freeze.json','implementation_freeze.json']:
        for path,digest in read(HERE/frozen)['files'].items():assert sha(path)==digest,path
    assert sha(HERE/'protocol.json')=='28aaa35411c589a434174fc720127548374278b3aed1d45485c5edd0b3017aa0'
    result=read(HERE/'results.json');inference=read(HERE/'independent_inference_verification.json')
    state=read(HERE/'independent_state_verification.json')
    assert result['status']=='native_input_support_rejected'and not result['goal_complete']
    assert read(HERE/'semantic_preflight.json')['correct']==6
    assert inference['documents']==38 and inference['independent_decimal_blocks']==103 and inference['tokens']==15802
    assert state['actual_close_states_checked']==42 and not state['support_gate_passed']
    assert '56 passed'in(HERE/'tests.log').read_text()
    assert not(HERE/'runtime/accounts_v1').exists()
    baseline=state['original14financial_files_exact']
    for path,digest in baseline.items():assert sha(path)==digest,path
    model=read(HERE/'runtime/model/COMPLETE.json')
    for row in model['files']:assert sha(HERE/'runtime/model'/row['name'])==row['sha256']
    sources=[ROOT/'agent/src/quantlib/frozen_nli.py',ROOT/'agent/backtest/loaders/fomc_nli.py',ROOT/'agent/backtest/loaders/fomc_nli.md',ROOT/'agent/backtest/loaders/fomc_text.py',
             ROOT/'agent/tests/quantlib/test_frozen_nli.py',ROOT/'agent/tests/backtest/test_fomc_nli.py',
             ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']
    for source in sources:
        archive=HERE/'owner_sources'/source.relative_to(ROOT)
        archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(source.read_bytes())
    save(HERE/'results_final.json',dict(**result,independent_inference=inference,
        independent_state=state,synthetic_probe_matches=6,synthetic_probes=6,
        native_implementation=True,upstream_official_implementation=False,
        planned_native_accounts=4,started_native_accounts=0,actual_initial_benches=0,
        new_registry_factors=0,native_factor_analysis_calls=0,tests_passed=56,
        independent_OOS=False,production_eligible=False,new_market_requests=0,
        new_dividend_requests=0,new_corporate_action_requests=0,orders=0,services_changed=False))
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))}
    files.update(baseline)
    for row in read(HERE/'runtime/documents.json'):files[row['source_path']]=sha(row['source_path'])
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),native_accounts=0,actual_benches=0,original14financial_files_unchanged=True,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),'files',sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
