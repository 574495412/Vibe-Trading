"""Verify all native results, including a bench whose audit write was interrupted."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
import sqlite3

from audit_cash import audit_account
from common import HERE, ROOT, read, save, sha

FIELDS=('equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json',
        'corporate_action_journal.json','target_positions.csv')


def compare(left,right,fields=FIELDS):
    paths=[Path(row['run_dir'])/'artifacts' for row in (left,right)]
    hashes={f:[sha(p/f) for p in paths] for f in fields}
    return dict(left=left['key'],right=right['key'],hashes=hashes,
                differences=[f for f,v in hashes.items() if v[0]!=v[1]])


def main():
    parser=ArgumentParser()
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    manifest=read(out/'batch_manifest.json')
    prepared_path=Path(manifest['prepared'])/'prepared.json'
    assert sha(prepared_path)==manifest['prepared_sha256']
    prep=read(prepared_path)
    (market,)=manifest['markets']
    item=prep['markets'][market]
    assert prep['protocol_sha256']==sha(HERE/'protocol.json')
    for path,digest in {**prep['source_and_input_hashes'],**item['input_hashes']}.items():
        assert sha(path)==digest,path
    for path,digest in manifest['source_hashes'].items():
        assert sha(out/'owner_sources'/Path(path).relative_to(ROOT))==digest
        if sha(path)!=digest:
            assert path==str(HERE/'run_native.py')
            assert sha(HERE/'runtime/owner_sources/run_native.before_storage_recovery.py')==digest
    for key in ('bridge','base_config','risk'):
        path=item[key+'_path'] if key=='risk' else item[key]
        assert sha(path)==item[key+'_sha256']
    protocol=deepcopy(read(HERE/'protocol.json'))
    protocol['markets'][market].update(protocol['source_contracts'][market])
    original={row['key']:row for row in read(out/'accounts.json')}
    audited={row['key']:row for row in read(out/'per_account_audits.json')}
    rows=[]
    failures=[]
    recovered=[]
    db_path=out/'strategy_store.db'
    with sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for path in sorted((out/'runs').iterdir()):
            if not path.is_dir():
                continue
            provenance_path=path/'research_provenance.json'
            if not provenance_path.exists():
                assert args.batch=='us_allocation_v1'
                failures.append(dict(run_dir=str(path),return_evidence='UNKNOWN',reason='ENOSPC before provenance/runner'))
                continue
            provenance=read(provenance_path)
            case=provenance['case']
            assert provenance['source_hashes']==manifest['source_hashes']
            assert provenance['prepared_sha256']==manifest['prepared_sha256']
            for file,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:
                assert sha(path/file)==provenance[key]
            bench=db.execute('select * from bench_history where artifact_id=?',[case['artifact_id']]).fetchall()
            receipt_path=path/'backtest_tool_receipt.json'
            if not receipt_path.exists():
                assert not bench and args.batch=='us_allocation_v1'
                failures.append(dict(case,return_evidence='UNKNOWN',reason='ENOSPC before native completion'))
                continue
            receipt=read(receipt_path)
            if receipt['status']!='ok':
                assert not bench
                failures.append(dict(case,return_evidence='UNKNOWN',reason=receipt.get('error')))
                continue
            assert len(bench)==1 and bench[0]['run_dir']==str(path)
            assert read(path/'state.json')['status']=='success' and receipt['bench_record']['status']=='recorded'
            assert bench[0]['bench_type']=='initial'
            row=audited.get(case['key'])
            if row is None:
                assert args.batch=='us_accounting_v1' and case['key']=='US_monthly_baseline_residual_standard_zero'
                row=audit_account(original[case['key']],item,protocol,db)
                recovered.append(case['key'])
            assert row['selection_sessions']==len(item['calendars']['monthly']['executions'])
            assert row['max_target_error']<1e-10 and row['max_nav_error']<1e-5
            assert abs(row['max_drawdown']-bench[0]['max_drawdown'])<2e-6
            rows.append(row)
        assert len(rows)==db.execute('select count(*) from bench_history').fetchone()[0]
    complete=out/'completion.json'
    if complete.exists():
        status=read(complete)
        assert status['tool_success']==len(rows) and status['attempts']==len(rows)+len(failures)
    else:
        assert args.batch in ('us_allocation_v1','us_accounting_v1')
        assert 'No space left on device' in (HERE/(args.batch+'.log')).read_text()
    if manifest.get('only_case'):
        assert {row['key'] for row in rows+failures}==set(manifest['only_case'])
    save(out/'verified.json',dict(batch=args.batch,market=market,accounts=rows,failures=failures,
        actual_benches=len(rows),attempts=len(rows)+len(failures),interrupted=not complete.exists(),
        reaudited_completed_benches=recovered))
    print('VERIFIED',args.batch,len(rows),'native benches',len(failures),'unknown',flush=True)


if __name__=='__main__':
    main()
