"""Seal terminal native sources/accounts, preserving superseded input evidence."""
from contextlib import closing
from datetime import datetime, timezone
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

    previous=read(HERE/'implementation_freeze.json')['files']
    old_owner_copies={str(ROOT/'agent/backtest/loaders/alfred_sahm_realtime.py'):
        HERE/'references/initial_alfred_sahm_realtime.py',
        str(ROOT/'agent/tests/test_alfred_sahm_realtime.py'):
        HERE/'references/initial_test_alfred_sahm_realtime.py'}
    for path,digest in previous.items():
        if path in old_owner_copies:
            check({str(old_owner_copies[path]):digest})
        else:check({path:digest})
    check(read(HERE/'implementation_freeze_v2.json')['files'])
    prep=read(HERE/'runtime/inputs_recent/prepared.json')
    check(prep['source_and_input_hashes']);check(prep['markets']['US']['input_hashes'])
    check(read(HERE/'storage_seed_admission.json')['quote_hashes'])
    check(read(HERE/'description_correction_receipt.json')['financial_hashes_exact'])
    final=read(HERE/'final_verification.json');result=read(HERE/'results.json')
    check(final['original14financial_files_exact'])
    assert final['complete_native_accounts']==final['actual_initial_benches']==4
    assert result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==4
    assert not result['unknown_accounts'] and not result['target_historical_candidate_found']
    assert not result['goal_complete'] and not result['independent_oos']
    assert final['actual_native_exposure_constants_checked']==168
    assert sum(a['target_cells_checked']for a in final['fresh_cash_nav_and_targets_audits'])==1764524
    assert all(a['max_target_error']<1e-10 for a in final['fresh_cash_nav_and_targets_audits'])
    assert '35 passed'in(HERE/'tests_v3.log').read_text()
    assert read(HERE/'independent_source_verification.json')['archive_decimal_cells_checked']==2310
    assert read(HERE/'independent_source_verification.json')['independent_monthly_states_checked']==42
    snapshot=Path(final['snapshot']);check({str(snapshot):final['snapshot_sha256']})
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    hypotheses=read(HERE/'runtime/accounts_v1/hypotheses.json')
    assert len(hypotheses)==4 and all(x['status']=='rejected'for x in hypotheses)
    assert len(read(HERE/'native_doc_readback.json'))==2
    for relative in ['agent/backtest/loaders/alfred_sahm_realtime.md',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']:
        path=ROOT/relative;check({str(path):sha(path)})
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts
        and p.suffix!='.tmp'and not p.name.endswith(('-wal','-shm'))}
    files.update(dependencies)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),native_accounts=4,actual_initial_benches=4,goal_complete=False,
        previous_owner_reproducibility_copies={k:str(v)for k,v in old_owner_copies.items()}))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),'files',sha(HERE/'evidence_manifest.json'))


if __name__=='__main__':main()
