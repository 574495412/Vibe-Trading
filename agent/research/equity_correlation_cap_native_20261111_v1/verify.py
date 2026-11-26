"""Check the actual native strategy store and audited run artifacts."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sqlite3

from common import HERE,ROOT,read,save,sha

FILES=('equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json',
       'corporate_action_journal.json','target_positions.csv')


def compare(left,right,fields=FILES):
    paths=[Path(row['run_dir'])/'artifacts' for row in (left,right)]
    hashes={f:[sha(p/f) for p in paths] for f in fields}
    return dict(left=left['key'],right=right['key'],hashes=hashes,
                different=[f for f,v in hashes.items() if v[0]!=v[1]])


def main():
    parser=ArgumentParser()
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    manifest=read(out/'batch_manifest.json')
    completion_path=out/'completion.json'
    recovery=not completion_path.exists()
    completion=read(out/('recovered_completion.json' if recovery else 'completion.json'))
    assert completion['source_drift'] is False
    path=Path(manifest['prepared'])/'prepared.json'
    assert sha(path)==manifest['prepared_sha256']
    prep=read(path)
    cohort=prep['cohort']
    assert cohort==manifest['cohort'] and prep['protocol_sha256']==sha(HERE/'protocol.json')
    (market,)=manifest['markets']
    item=prep['markets'][market]
    for file,digest in {**prep['source_and_input_hashes'],**item['input_hashes'],**manifest['source_hashes']}.items():
        assert sha(file)==digest,file
    for file,digest in manifest['source_hashes'].items():
        assert sha(out/'owner_sources'/Path(file).relative_to(ROOT))==digest
    for name in ('bridge','base_config'):
        assert sha(item[name])==item[name+'_sha256']
    for score in item['scores'].values():
        assert sha(score['path'])==score['sha256']
    attempts=read(out/'accounts.json')
    keys={f'{cohort}_monthly_{p}_{c}_{v}' for p in manifest['selected_policies']
          for c in manifest['selected_costs'] for v in manifest['selected_claims']}
    if manifest['only_case']:
        keys &= set(manifest['only_case'])
    if recovery:
        assert completion['original_manifest_sha256']==sha(out/'batch_manifest.json')
        assert set(completion['missing_case_keys']) <= keys
        keys -= set(completion['missing_case_keys'])
    assert {r['key'] for r in attempts}==keys
    assert len(attempts)==len(keys)==completion['attempts']
    audit_path=out/('recovered_account_audits.json' if recovery else 'per_account_audits.json')
    audited={r['key']:r for r in read(audit_path)} if audit_path.exists() else {}
    assert set(audited)=={r['key'] for r in attempts if r['status']=='ok'}
    rows=[]
    failures=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in attempts:
            run=Path(row['run_dir'])
            metadata=read(run/'research_provenance.json')
            assert metadata['prepared_sha256']==manifest['prepared_sha256']
            assert metadata['source_hashes']==manifest['source_hashes']
            for f,k in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),
                        ('data_bridge.yaml','bridge_sha256'),('code/score_panel.csv','score_sha256'),
                        ('code/correlation_pairs.npz','pair_sha256')]:
                assert sha(run/f)==metadata[k]
            assert metadata['score_sha256']==item['scores'][row['policy']]['sha256']
            assert metadata['bridge_sha256']==item['bridge_sha256']
            assert metadata['pair_sha256']==item['pair_matrix']['sha256']
            bench=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall()
            receipt=read(run/'backtest_tool_receipt.json')
            state=read(run/'state.json')['status']
            if row['status']!='ok':
                assert not bench and state in ('failed','failure')
                lines=(receipt.get('stderr','')+'\n'+receipt.get('stdout','')).splitlines()
                errors=[line for line in lines if line.startswith(('ValueError:','RuntimeError:','AssertionError:'))]
                unresolved=re.findall(r'UNRESOLVED_MATERIAL_ACTION:[A-Z0-9.]+:\d{4}-\d{2}-\d{2}', ''.join(lines))
                failures.append(dict(row,return_evidence='UNKNOWN',unresolved_actions=sorted(set(unresolved)),
                                     error=errors[-1] if errors else receipt.get('error')))
                continue
            assert state=='success' and receipt['bench_record']['status']=='recorded'
            assert len(bench)==1 and bench[0]['run_dir']==str(run)
            record=audited[row['key']]
            assert abs(bench[0]['max_drawdown']-record['max_drawdown'])<2e-6
            assert record['selection_sessions']==len(item['calendars']['monthly']['executions'])
            assert record['maximum_elective_replacements']<=1
            assert record['max_target_error']<1e-10 and record['max_nav_error']<1e-5 and record['max_cash_error']<1e-5
            rows.append(record)
        assert len(rows)==db.execute('select count(*) from bench_history').fetchone()[0]==completion['tool_success']
    check=[]
    if cohort=='HK':
        prior_ref=read(HERE/'protocol.json')['inputs']['prior_results']
        assert sha(prior_ref['path'])==prior_ref['sha256']
        prior=[v for v in read(prior_ref['path'])['accounts'] if v['cohort']=='HK' and v['policy']=='baseline']
        for r in rows:
            if r['policy']=='baseline':
                p=next(v for v in prior if v['cost']==r['cost'] and v['claim']==r['claim'])
                check.append(compare(p,r))
    save(out/'verified.json',dict(batch=args.batch,cohort=cohort,attempts=len(attempts),actual_benches=len(rows),
        accounts=rows,failures=failures,full_control_comparisons=check,recovered_after_interruption=recovery))
    print('VERIFIED',args.batch,len(rows),'native benches;',len(failures),'unknown;',
          sum(not c['different'] for c in check),'full-control byte matches',flush=True)


if __name__=='__main__':
    main()
