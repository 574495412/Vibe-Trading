"""Seal actual predictive rejection; no funded account or bench is invented."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    dependencies={}

    def check(files):
        for path,digest in files.items():
            assert sha(path)==digest,path
            if path in dependencies:assert dependencies[path]==digest,path
            dependencies[path]=digest

    frozen=read(HERE/'implementation_freeze.json')
    check(frozen['files']);check(frozen['input_hashes'])
    check(read(HERE/'screen_freeze.json')['files'])
    check(read(HERE/'runtime/source_dependencies.json'))
    check(read(HERE/'runtime/peer_dependencies.json'))
    baseline=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    check(baseline)
    screen=read(HERE/'screen_results.json');inputs=read(HERE/'independent_input_verification.json')
    diagnostics=read(HERE/'independent_diagnostic_verification.json')
    assert screen['actual_factor_analysis_calls']==6
    assert screen['input_coverage_gate'] and not screen['duplicate'] and not screen['predictive_gate']
    assert not screen['conditional_account_admission'] and not screen['goal_complete']
    assert screen['new_accounts']==screen['new_benches']==0
    assert inputs['raw_metadata_records_checked']==13955 and inputs['stock_decisions_checked']==20790
    assert inputs['native_announcement_functions_called']==0
    assert diagnostics['independent_scipy_IC_rows']==168 and diagnostics['diagnostic_group_index_cells']==840
    assert '38 passed'in(HERE/'tests_v2.log').read_text()
    assert len(read(HERE/'native_doc_readback.json'))==5
    snapshot=Path(diagnostics['snapshot']);check({str(snapshot):diagnostics['snapshot_sha256']})
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==1
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
    save(HERE/'results.json',dict(status='native_predictive_gate_rejected',factor_id='core_announcement_return_sum',
        actual_native_FA_calls=6,native_Registry_calls=7,new_research_definitions=1,new_accepted_stock_alphas=0,
        core_inventory=dict(total=116,upstream=3,research=107,validated_crypto=6),
        summaries=screen['summaries'],input_verification=inputs,diagnostic_verification=diagnostics,
        largest_cached_peer_absPearson=.938840103075791,highly_correlated_filing_response_variant=True,
        new_native_accounts=0,new_actual_benches=0,isolated_factor_disabled=1,
        calendar_cagr=None,max_drawdown=None,original14financial_files_exact=baseline,
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    for relative in ['agent/backtest/loaders/announcement_return_inputs.md']:
        path=ROOT/relative;check({str(path):sha(path)})
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts
        and p.suffix!='.tmp'and not p.name.endswith(('-wal','-shm'))}
    files.update(dependencies)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),actual_native_FA_calls=6,native_accounts=0,actual_benches=0,
        original14financial_files_unchanged=True,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),'files',sha(HERE/'evidence_manifest.json'))


if __name__=='__main__':main()
