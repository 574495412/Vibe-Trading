"""Sequential bounded input capture; no factor, price, return or account reads."""
from pathlib import Path
from collections import Counter
import datetime
import hashlib
import json
import os
import shutil
import time

from backtest.loaders.sec_earnings_text import capture_text
from backtest.loaders.sec_filing_headers import filing_header_url
from backtest.loaders.sec_policy_documents import admit_policy_header,admit_policy_document,policy_review_hits
from backtest.loaders.source_archive import archive_new_capture,read_capture_bytes

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
RUNTIME=HERE/'runtime'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(path,value):
    path=Path(path);tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n');tmp.replace(path)


class CaptureStop(RuntimeError):pass


def bounds(protocol):
    limit=protocol['storage']
    if shutil.disk_usage(HERE).free<limit['minimum_free_bytes']+limit['maximum_response_bytes']:
        raise CaptureStop('disk_floor')
    if sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file())+limit['maximum_response_bytes']>limit['maximum_study_bytes']:
        raise CaptureStop('study_size_limit')


def stage(directory,name,url,protocol,reuse):
    bounds(protocol)
    receipt_path=directory/(name+'.receipt.json');raw=directory/(name+'.raw')
    if raw.exists() or receipt_path.exists():raise RuntimeError('No implicit retry/overwrite')
    if reuse:
        if name=='header':
            old_path=Path(reuse['header_receipt']);old=read(old_path)
            if not(old['status_code']==200 and old['complete'] and old['url']==old['returned_url']==url):
                raise ValueError('Existing header capture is not successful exact source')
            body=read_capture_bytes(old)
            reused_source=str(old_path)
        else:
            old=reuse['primary_previous_receipt'];old_path=ROOT/old['path']
            if not(old['status']==200 and old['complete'] and old['url']==old['returned_url']==url and sha(old_path)==old['sha256']):
                raise ValueError('Existing primary source identity changed')
            body=old_path.read_bytes();reused_source=str(old_path)
        receipt=dict(url=url,returned_url=url,status_code=200,content_type='text/html',complete=True,
                     captured_at=None,reused_source=reused_source,reuse_at=now(),new_HTTP=False)
    else:
        response=capture_text(url,maximum_bytes=protocol['storage']['maximum_response_bytes'])
        body=response.body
        receipt=dict(url=url,returned_url=response.returned_url,status_code=response.status_code,
                     content_type=response.content_type,complete=response.complete,captured_at=now(),new_HTTP=True)
    raw.write_bytes(body)
    receipt.update(path=str(raw),bytes=len(body),captured_bytes_sha256=sha(raw))
    if receipt['complete'] and receipt['status_code']==200:receipt['document_sha256']=receipt['captured_bytes_sha256']
    save(receipt_path,receipt)
    if receipt['status_code'] in (403,429):raise CaptureStop('provider_denied_'+str(receipt['status_code']))
    if not(receipt['complete'] and receipt['status_code']==200 and receipt['url']==receipt['returned_url']):
        raise ValueError('source_status_size_redirect_unknown')
    return body


def main():
    assert not RUNTIME.exists(),'Existing capture requires explicit state audit;no automatic resume'
    for file,expected in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(file)==expected,file
    for file,expected in read(HERE/'input_dependencies.json').items():assert sha(file)==expected,file
    protocol=read(HERE/'protocol.json');manifest=read(HERE/'manifest.json')
    RUNTIME.mkdir();corpus=RUNTIME/'corpus';corpus.mkdir()
    save(RUNTIME/'process.json',dict(pid=os.getpid(),command='capture.py',started_at=now()))
    counts=Counter();reasons=Counter();started=time.monotonic();stopped=None
    for event in manifest['events']:
        directory=corpus/(event['cik']+'__'+event['accession']);directory.mkdir()
        result=dict(event=event,status='unknown',started_at=now())
        try:
            if not event['ready_for_source_review']:
                result['reason']='metadata_unknown:'+','.join(event['reasons'])
            else:
                reuse=manifest['reuses'].get(event['accession'],{})
                if reuse.get('prior_header_denied'):
                    result['reason']='previous_provider_denial_not_retried'
                else:
                    header=stage(directory,'header',filing_header_url(event['cik'],event['accession']),protocol,
                                 reuse if 'header_receipt' in reuse else None)
                    result['header_admission']=admit_policy_header(header,event=event)
                    body=stage(directory,'primary',event['source_url'],protocol,
                               reuse if 'primary_previous_receipt' in reuse else None)
                    admitted=admit_policy_document(header,body,event=event)
                    review=policy_review_hits(admitted['visible_text'])
                    save(directory/'admission.json',admitted);save(directory/'review_hits.json',review)
                    result.update(status='primary_source_ready_for_semantic_review',
                                  admitted_source_sha256=admitted['document_sha256'],
                                  keyword_hits=review['keyword_hit_count'],policy_association_admitted=False)
        except CaptureStop as error:
            stopped=str(error);result['reason']=stopped
        except Exception as error:
            result['reason']=type(error).__name__+': '+str(error)[:500]
        result['completed_at']=now();save(directory/'result.json',result)
        for receipt_path in directory.glob('*.receipt.json'):
            archive_new_capture(read(receipt_path),owned_directory=directory)
        counts[result['status']]+=1
        if 'reason'in result:reasons[result['reason']]+=1
        progress=dict(pid=os.getpid(),attempted=sum(counts.values()),total=len(manifest['events']),
                      counts=dict(counts),reasons=dict(reasons),updated_at=now(),elapsed_seconds=time.monotonic()-started)
        save(RUNTIME/'progress.json',progress)
        if progress['attempted']%20==0:print(progress['attempted'],dict(counts),flush=True)
        if stopped:break
    save(RUNTIME/'terminal.json',dict(**progress,status='stopped'if stopped else'complete',
                                    stop_reason=stopped,unattempted=len(manifest['events'])-sum(counts.values()),
                                    completed_at=now(),factor_analysis_calls=0,accounts=0,benches=0))
    print('TERMINAL',read(RUNTIME/'terminal.json'),flush=True)


if __name__=='__main__':main()
