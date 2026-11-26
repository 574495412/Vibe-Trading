"""Audit a committed prefix of the live source job, not its unfinished tail."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
from html import unescape
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import subprocess

from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent
RUNTIME=HERE/'runtime'


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    progress=read(RUNTIME/'progress.json');process=read(RUNTIME/'process.json')
    observed=subprocess.run(['ps','-p',str(process['pid']),'-o','pid=,stat=,command='],capture_output=True,text=True)
    live=observed.returncode==0 and'policy_full_corpus_native_20261113_v1/capture.py'in observed.stdout
    if live:assert ' Z 'not in observed.stdout,'Zombie is not a running collector'
    else:assert(RUNTIME/'terminal.json').exists(),'Missing live handle/process is not permission to restart'
    previous=read(HERE/'latest_checkpoint.json')if(HERE/'latest_checkpoint.json').exists()else None
    previous_n=0;pinned_files=0;cursor=previous
    while cursor:
        assert sha(cursor['path'])==cursor['sha256'],'Checkpoint chain changed'
        old=read(cursor['path'])
        if cursor is previous:previous_n=old['committed_prefix_checked']
        for path,digest in old['files'].items():assert sha(path)==digest,path
        pinned_files+=len(old['files']);cursor=old.get('previous_checkpoint')
    for file,digest in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(file)==digest,file
    manifest=read(HERE/'manifest.json');n=progress['attempted'];events=manifest['events'][:n]
    counts=Counter();reasons=Counter();statuses=Counter();reused=0;admitted=0;multi=0;files={}
    assert previous_n<=n
    if previous_n==n and previous is not None:
        print(dict(live_process_verified=live,pid=process['pid'],committed_prefix_checked=n,
                   previous_checkpoint_revalidated=True,no_new_committed_events=True),flush=True)
        return
    for index,event in enumerate(events):
        directory=RUNTIME/'corpus'/(event['cik']+'__'+event['accession'])
        result=read(directory/'result.json');assert result['event']==event
        counts[result['status']]+=1
        if'reason'in result:reasons[result['reason']]+=1
        sources={}
        for receipt_path in directory.glob('*.receipt.json'):
            receipt=read(receipt_path);body=read_capture_bytes(receipt)
            logical=Path(receipt['path']);assert not logical.exists(),'Committed bytes must be archived'
            if receipt['new_HTTP']:
                statuses[str(receipt['status_code'])]+=1
                assert receipt['url']not in manifest['sources'],'Old attempted URL must not be fetched again'
                request=read(directory/(receipt_path.name.split('.')[0]+'.request.json'))
                assert request['maximum_attempts']==1 and request['url']==receipt['url']
            else:
                old=manifest['sources'][receipt['url']];assert old['state']=='reuse_successful_source'
                assert hashlib.sha256(body).hexdigest()==old['selected']['document_sha256'];reused+=1
            sources[receipt_path.name.split('.')[0]]=(receipt,body)
        if not event['ready_for_source_review']:assert not sources
        if result['status']=='primary_source_ready_for_semantic_review':
            admitted+=1;proof=read(directory/'admission.json');review=read(directory/'review_hits.json')
            assert set(sources)=={'header','primary'}
            for r,body in sources.values():assert r['status_code']==200 and r['complete']and r['url']==r['returned_url']
            assert proof['coregistrant_contract']=='exact_target_cik_v1'
            assert proof['target_is_sole_document_subject_certified']is False
            assert proof['policy_association_admitted']is False and review['policy_association_admitted']is False
            machine=[s for s in re.findall(r'<!--(.*?)-->',sources['header'][1].decode('utf-8'),re.S)if'<SEC-HEADER>'in s]
            assert len(machine)==1;machine=machine[0]
            def one(tag,source=machine):
                values=re.findall(r'^<'+tag+r'>([^\r\n]+)',source,re.M);assert len(values)==1,(event['accession'],tag)
                return unescape(values[0].strip())
            assert one('ACCESSION-NUMBER')==event['accession']and one('TYPE')=='8-K'
            assert one('FILING-DATE')==event['filing_date'].replace('-','')
            assert '8.01'in re.findall(r'^<ITEMS>([^\r\n]+)',machine,re.M)
            fs=re.findall(r'^<FILER>\s*(.*?)^</FILER>',machine,re.M|re.S)
            expected=[dict(cik=one('CIK',f).zfill(10),filer_name=one('CONFORMED-NAME',f))for f in fs]
            assert expected==proof['source_filers']
            target=[f for f in expected if f['cik']==event['cik']]
            assert len(target)==1 and target[0]['filer_name']==proof['filer_name']
            assert proof['source_has_multiple_filers']==(len(fs)>1);multi+=int(len(fs)>1)
            accepted=datetime.strptime(one('ACCEPTANCE-DATETIME'),'%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
            utc=accepted.astimezone(ZoneInfo('UTC'))
            assert datetime.fromisoformat(proof['published_at'])==utc
            assert datetime.fromisoformat(proof['modeled_available_at'])==utc+timedelta(hours=1)
            assert proof['document_sha256']==hashlib.sha256(sources['primary'][1]).hexdigest()
            for hit in review['hits']:assert proof['visible_text'][hit['start']:hit['end']]==hit['evidence']
        if index>=previous_n:
            for path in directory.iterdir():
                if path.is_file():files[str(path)]=sha(path)
    assert dict(counts)==progress['counts']and dict(reasons)==progress['reasons']
    assert dict(statuses)==progress['new_HTTP_status_counts']and reused==progress['successful_source_reuses']
    stamp=datetime.now(ZoneInfo('UTC')).strftime('%Y%m%dT%H%M%SZ')
    output=HERE/'checkpoints'/f'prefix_{n:06}_{stamp}.json';output.parent.mkdir(exist_ok=True)
    report=dict(checked_at=stamp,live_process_verified=live,pid=process['pid'],progress_source_timestamp=progress['updated_at'],
        cohort_total=6229,committed_prefix_checked=n,admitted_source_documents=admitted,multi_filer_source_documents=multi,
        source_status_counts=dict(statuses),successful_reuses=reused,unknown_reasons=dict(reasons),files=files,
        previous_checkpoint=previous,committed_suffix_start=previous_n,
        cumulative_pinned_source_files=pinned_files+len(files),
        collector_complete=(RUNTIME/'terminal.json').exists(),complete_history_verified=False,semantics_complete=False,
        historical_firstseen_certified=False,new_FA=0,new_accounts=0,new_benches=0,goal_complete=False)
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    (HERE/'latest_checkpoint.json').write_text(json.dumps(dict(path=str(output),sha256=sha(output),
        committed_prefix_checked=n,live_process_verified=live,goal_complete=False),indent=2)+'\n')
    print({k:v for k,v in report.items()if k!='files'},flush=True)


if __name__=='__main__':main()
