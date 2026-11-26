"""Verify native artifacts and preserve both interrupted preflight accounts."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
import sqlite3
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha

ARTIFACTS = ('equity.csv','fills.jsonl','trades.csv','positions.csv',
             'cash_account_journal.json','corporate_action_journal.json')
HK_ARTIFACTS = ('timed_dividend_claims.json','timed_dividend_journal.json')


def artifact_diff(a, b, market):
    names = ARTIFACTS + (HK_ARTIFACTS if market == 'HK' else ())
    left = Path(a['run_dir'])/'artifacts'
    right = Path(b['run_dir'])/'artifacts'
    hashes = {file:[sha(left/file),sha(right/file)] for file in names}
    return dict(left=a['key'],right=b['key'],files=hashes,
                differences=[f for f,v in hashes.items() if v[0]!=v[1]])


def db_read(path):
    wal=path.with_name(path.name+'-wal')
    assert not wal.exists() or wal.stat().st_size==0
    connection=sqlite3.connect(path.as_uri()+'?immutable=1',uri=True)
    connection.row_factory=sqlite3.Row
    return connection


def source_audit(out, manifest, prep):
    for file,digest in {**prep['source_and_input_hashes'],**manifest['source_hashes']}.items():
        assert sha(file)==digest,file
    for file,digest in manifest['source_hashes'].items():
        assert sha(out/'owner_sources'/Path(file).relative_to(ROOT))==digest,file


def settlement_audit(item,source):
    sys.path.insert(0,str(ROOT/'agent'))
    from backtest.engines.global_equity import GlobalEquityEngine
    before_item=read(source['path'])['markets']['HK']
    before=read(before_item['base_config'])
    after=read(item['base_config'])
    original=GlobalEquityEngine(before,market='hk')
    corrected=GlobalEquityEngine(after,market='hk')
    removed=sorted(set(before['hk_settlement_dates'])-set(after['hk_settlement_dates']))
    assert removed==['2023-09-01','2023-09-08']
    trades=['2023-08-31','2023-09-07']
    dates={day:[original._settlement_date(pd.Timestamp(day)),corrected._settlement_date(pd.Timestamp(day))]
           for day in trades}
    assert dates=={'2023-08-31':['2023-09-04','2023-09-05'],'2023-09-07':['2023-09-11','2023-09-12']}
    return dict(removed=removed,trade_dates_original_then_corrected_settlement=dates)


def main():
    parser=ArgumentParser()
    parser.add_argument('--market',choices=['US','HK'],required=True)
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    market=args.market
    out=HERE/'runtime'/args.batch
    manifest=read(out/'batch_manifest.json')
    assert manifest['markets']==[market]
    prepared=Path(manifest['prepared'])/'prepared.json'
    assert sha(prepared)==manifest['prepared_sha256']
    prep=read(prepared)
    assert prep['protocol_sha256']==sha(HERE/'protocol.json')
    item=prep['markets'][market]
    assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
    for file,digest in item['input_hashes'].items():
        assert sha(file)==digest,file
    protocol=read(HERE/'protocol.json')
    source_audit(out,manifest,prep)
    rows=read(out/'accounts.json')
    expected={(p,c,v) for p in manifest['selected_policies'] for c in manifest['selected_costs'] for v in manifest['selected_claims']}
    assert len(rows)==read(out/'completion.json')['attempts']==len(expected)
    assert {(r['policy'],r['cost'],r['claim']) for r in rows}==expected
    audited={row['key']:row for row in read(out/'per_account_audits.json')}
    assert set(audited)=={r['key'] for r in rows if r['status']=='ok'}
    checked=[]
    failures=[]
    cases={}
    with db_read(out/'strategy_store.db') as db:
        bench_count=db.execute('select count(*) from bench_history').fetchone()[0]
        assert bench_count==len(audited)==read(out/'completion.json')['tool_success']
        artifact_count=db.execute('select count(*) from artifacts').fetchone()[0]
        assert artifact_count==len(expected)+len(protocol['factor_ids_by_market'][market])
        assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        for row in rows:
            path=Path(row['run_dir'])
            provenance=read(path/'research_provenance.json')
            for file, field in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),
                                ('data_bridge.yaml','bridge_sha256')]:
                assert sha(path/file)==provenance[field]
            assert provenance['prepared_sha256']==sha(prepared)
            assert provenance['source_hashes']==manifest['source_hashes']
            receipt=read(path/'backtest_tool_receipt.json')
            bench=db.execute('select * from bench_history where artifact_id=?',(row['artifact_id'],)).fetchall()
            if row['status']!='ok':
                assert not bench and read(path/'state.json')['status'] in ('failed','failure')
                errors=[line for line in (receipt.get('stderr','')+'\n'+receipt.get('stdout','')).splitlines()
                        if line.startswith(('ValueError:','RuntimeError:'))]
                failures.append(dict(row,return_evidence='UNKNOWN',failure_reason=errors[-1] if errors else receipt.get('error')))
                continue
            record=audited[row['key']]
            assert record['complete'] and read(path/'state.json')['status']=='success'
            assert row['bench']['status']==receipt['bench_record']['status']=='recorded'
            assert len(bench)==1 and bench[0]['run_dir']==str(path) and bench[0]['bench_type']=='initial'
            assert abs(bench[0]['max_drawdown']-record['max_drawdown'])<2e-6
            assert record['selection_sessions']==len(item['calendars']['monthly']['decisions'])
            assert record['maximum_elective_replacements']<=protocol['replacement_limit']
            checked.append(record)
            cases[row['policy'],row['cost'],row['claim']]=record
    comparisons=[]
    for policy,cost,claim in sorted(cases):
        if claim=='gross' and (policy,cost,'zero') in cases:
            comparison=artifact_diff(cases[policy,cost,'gross'],cases[policy,cost,'zero'],market)
            comparisons.append(dict(comparison,policy=policy,cost=cost))

    # Preserve the first two executions; their native account state was
    # successful, but the original batch stopped in the audit binding.
    preflight_receipt=None
    if ('baseline','standard','gross') in cases:
        preflight=HERE/'runtime'/f'{market.lower()}_accounts_v1'
        (old,)=read(preflight/'accounts.json')
        original_manifest=read(preflight/'batch_manifest.json')
        for file,digest in original_manifest['source_hashes'].items():
            assert sha(preflight/'owner_sources'/Path(file).relative_to(ROOT))==digest
        assert old['status']=='ok' and old['bench']['status']=='recorded'
        with db_read(preflight/'strategy_store.db') as db:
            assert db.execute('select count(*) from bench_history').fetchone()[0]==1
            assert db.execute("select count(*) from artifacts where status='disabled'").fetchone()[0]==1+len(protocol['factor_ids_by_market'][market])
        repeat=artifact_diff(old,cases['baseline','standard','gross'],market)
        assert not repeat['differences']
        preflight_receipt=dict(bench_count=1,driver_error="Missing start/end binding in the independent audit",
            case=old,financial_artifact_parity=repeat,excluded_from_primary=True)
    save(out/'verified.json',dict(market=market,batch=args.batch,actual_benches=bench_count,
        attempts=len(rows),accounts=checked,failures=failures,disabled_artifacts=artifact_count,
        all_complete=not failures,claim_comparisons=comparisons,
        preflight=preflight_receipt,
        settlement_audit=settlement_audit(item,protocol['inputs']['HK']) if market=='HK' else None))
    print('VERIFIED',market,bench_count,'native benches',len(failures),'failed',
          sum(not r['differences'] for r in comparisons),'gross/zero pairs byte-identical')


if __name__=='__main__':
    main()
