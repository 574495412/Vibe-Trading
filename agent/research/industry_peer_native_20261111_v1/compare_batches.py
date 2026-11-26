"""Compare immutable financial artifacts and preserve the first batch failures."""
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save, sha

FILES = ('equity.csv','fills.jsonl','trades.csv','positions.csv',
         'cash_account_journal.json','corporate_action_journal.json')


def compare(left,right):
    def path(row,name):
        return Path(row['run_dir'])/'artifacts'/name
    a={name:sha(path(left,name)) for name in FILES}
    b={name:sha(path(right,name)) for name in FILES}
    return dict(left=left['key'],right=right['key'],left_hashes=a,right_hashes=b,
                changed_files=[name for name in FILES if a[name]!=b[name]])


def main():
    old=HERE/'runtime/accounts_v1'
    new=HERE/'runtime/accounts_v2'
    a,b=[read(d/'verified.json') for d in (old,new)]
    assert (a['attempts'],a['actual_benches'],a['disabled_artifacts'])==(24,20,28)
    assert (b['attempts'],b['actual_benches'],b['disabled_artifacts'])==(24,24,28)
    assert not a['all_complete'] and b['all_complete']
    for run,expected in ((old,20),(new,24)):
        with sqlite3.connect((run/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('select count(*) from bench_history').fetchone()[0]==expected
            assert db.execute("select count(*) from artifacts where status='disabled'").fetchone()[0]==28
    former=read(old/'batch_manifest.json')['source_hashes']
    for path,digest in former.items():
        assert sha(old/'owner_sources'/Path(path).relative_to(ROOT))==digest
    for path,record in read(HERE/'runtime/owner_sources/before_cil/manifest.json').items():
        assert sha(record['path'])==record['sha256']
        if path in former:
            assert former[path]==record['sha256']
    old_success=[]
    new_rows={row['key']:row for row in b['accounts']}
    for row in a['accounts']:
        paired=new_rows[row['key']]
        old_success.append(compare(row,paired))
        assert not paired['stock_merger_cil_entitlements']
    repaired=[]
    for row in a['failures']:
        assert row['bench_rows']==0 and row['return_evidence']=='UNKNOWN'
        assert row['failure_reason']=='ValueError: UNRESOLVED_MATERIAL_ACTION:CTRA.US:2026-05-07:STOCK_MERGER'
        v=new_rows[row['key']]
        assert row['policy']==v['policy']=='industry'
        (entitlement,)=v['stock_merger_cil_entitlements']
        repaired.append(dict(key=v['key'],old_failure=row['failure_reason'],old_bench_rows=0,
                             repaired_bench=v['bench'],entitlement=entitlement))
    claim_comparisons=[]
    for gross in (r for r in b['accounts'] if r['claim']=='gross'):
        zero=next(r for r in b['accounts'] if r['policy']==gross['policy'] and r['cost']==gross['cost'] and r['claim']=='zero')
        contrast=compare(gross,zero)
        contrast.update(policy=gross['policy'],cost=gross['cost'],
                        gross_minus_zero_final_value=gross['final_value']-zero['final_value'],
                        gross_minus_zero_cagr=gross['calendar_cagr']-zero['calendar_cagr'])
        claim_comparisons.append(contrast)
    assert len(old_success)==20 and len(repaired)==4 and len(claim_comparisons)==12
    save(HERE/'batch_comparison.json',dict(files=FILES,old_successful_comparisons=old_success,
         old_successful_byte_equal=sum(not r['changed_files'] for r in old_success),
         old_failures_repaired=repaired,claim_comparisons=claim_comparisons,
         claim_pairs_byte_equal=sum(not r['changed_files'] for r in claim_comparisons),
         original_benches_unchanged=True,old_owner_archive_verified=True))
    assert all(not r['changed_files'] for r in old_success), 'Review unexpected old-account differences'
    print('BATCH_COMPARISON',len(old_success),'untouched and',len(repaired),'repaired; gross/zero equal:',
          sum(not r['changed_files'] for r in claim_comparisons),'of',len(claim_comparisons))


if __name__=='__main__':
    main()
