"""Close native financial and source evidence after terminal readback."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import sqlite3

from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    protocol=read(HERE/'protocol.json');prepared=read(HERE/'runtime/inputs_recent/prepared.json')
    for path,digest in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
    for path,digest in prepared['source_and_input_hashes'].items():assert sha(path)==digest,path
    for path,digest in prepared['markets']['US']['input_hashes'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'description_correction_receipt.json')['financial_hashes_exact'].items():assert sha(path)==digest,path
    assert sha(HERE/'hypotheses_before_rejection.json')==read(HERE/'description_correction_receipt.json')['after_sha256']
    result=read(HERE/'results.json');verification=read(HERE/'final_verification.json')
    assert result['native_attempts']==result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==4
    assert not result['unknown_accounts']and not result['target_historical_candidate_found']
    assert len(read(HERE/'runtime/accounts_v1/hypotheses.json'))==4
    assert all(r['status']=='rejected'for r in read(HERE/'runtime/accounts_v1/hypotheses.json'))
    assert '31 passed'in(HERE/'tests.log').read_text()
    assert verification['actual_native_exposure_constants_checked']==168
    snapshot=Path(verification['snapshot']);assert sha(snapshot)==verification['snapshot_sha256']
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    native_read=read(HERE/'references/native_doc_readback_v3.json')
    assert sum(r['pages_read']for r in native_read.values())==5
    assert all(r['status']=='ok'and not r['truncated']for r in native_read.values())
    sources=read(HERE/'independent_source_verification.json')
    assert sources['exact_rational_tones_verified']==38 and sources['monthly_states_and_budgets_verified']==42
    assert sources['parts_verified']==974 and sources['source_pairs']==223
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and p.suffix not in{'.tmp'}and not p.name.endswith(('-wal','-shm'))}
    dependencies=dict(prepared['source_and_input_hashes'])
    dependencies.update(prepared['markets']['US']['input_hashes'])
    dependencies.update(protocol['inputs'])
    for path,digest in dependencies.items():assert sha(path)==digest,path
    files.update(dependencies)
    originals=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path,digest in originals.items():assert sha(path)==digest,path
    files.update(originals)
    for path in [ROOT/'agent/backtest/loaders/fomc_lexicon.py',ROOT/'agent/backtest/loaders/fomc_lexicon.md',
        ROOT/'agent/tests/test_fomc_lexicon.py',ROOT/'agent/src/skills/factor-research/SKILL.md',
        ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        files[str(path)]=sha(path)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),native_accounts=4,actual_initial_benches=4,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),'files',sha(HERE/'evidence_manifest.json'))


if __name__=='__main__':main()
