"""Full cached-index cohort via native source owners; not a financial engine."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import os
import shutil
import signal
import time

from backtest.loaders.sec_earnings_text import capture_text
from backtest.loaders.sec_filing_headers import filing_header_url
from backtest.loaders.sec_policy_documents import admit_policy_header,admit_policy_document,policy_review_hits
from backtest.loaders.source_archive import archive_new_capture,read_capture_bytes

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
RUNTIME=HERE/'runtime'
STOP_SIGNAL=None


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def now():return datetime.now(timezone.utc).isoformat()
def save(path,value):
    path=Path(path);tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n');tmp.replace(path)
def size(path):return sum(p.stat().st_size for p in Path(path).rglob('*')if p.is_file())


class CaptureStop(RuntimeError):pass


def on_signal(number,frame):
    global STOP_SIGNAL
    STOP_SIGNAL=number


def check_bounds(protocol,committed,directory):
    limits=protocol['storage']
    reserve=2*limits['maximum_response_bytes']+limits['overhead_reserve_bytes']
    if shutil.disk_usage(HERE).free<limits['minimum_free_bytes']+reserve:raise CaptureStop('disk_floor')
    if committed+size(directory)+reserve>limits['maximum_study_bytes']:raise CaptureStop('study_size_limit')


def stage(directory,name,url,protocol,catalog,committed):
    if STOP_SIGNAL is not None:raise CaptureStop('requested_signal_'+str(STOP_SIGNAL))
    check_bounds(protocol,committed,directory)
    receipt_path=directory/(name+'.receipt.json');raw=directory/(name+'.raw')
    if receipt_path.exists()or raw.exists():raise CaptureStop('existing_source_no_implicit_retry')
    existing=catalog.get(url)
    if existing:
        if existing['state']!='reuse_successful_source':raise ValueError(existing['state'])
        selected=existing['selected']
        if selected['kind']=='native_capture':
            old=read(selected['receipt_path']);body=read_capture_bytes(old)
        else:
            entries=read(selected['receipt_path'])
            matches=[e for e in entries if e['url']==url and e['status']==200 and e['complete']]
            if len(matches)!=1:raise CaptureStop('frozen_case_source_changed')
            body=Path(selected['raw_path']).read_bytes()
        if hashlib.sha256(body).hexdigest()!=selected['document_sha256']:raise CaptureStop('frozen_reuse_bytes_changed')
        receipt=dict(url=url,returned_url=url,status_code=200,content_type='text/html',complete=True,
                     new_HTTP=False,captured_at=None,reused_receipt=selected['receipt_path'],reuse_at=now())
    else:
        save(directory/(name+'.request.json'),dict(url=url,requested_at=now(),maximum_attempts=1))
        response=capture_text(url,maximum_bytes=protocol['storage']['maximum_response_bytes'])
        body=response.body
        receipt=dict(url=url,returned_url=response.returned_url,status_code=response.status_code,
                     content_type=response.content_type,complete=response.complete,new_HTTP=True,captured_at=now())
    raw.write_bytes(body)
    receipt.update(path=str(raw),bytes=len(body),captured_bytes_sha256=sha(raw))
    if receipt['complete']and receipt['status_code']==200:receipt['document_sha256']=receipt['captured_bytes_sha256']
    save(receipt_path,receipt)
    if receipt['status_code']in(403,429):raise CaptureStop('provider_denied_'+str(receipt['status_code']))
    if not(receipt['status_code']==200 and receipt['complete']and receipt['url']==receipt['returned_url']):
        raise ValueError('source_status_size_redirect_unknown')
    return body


def main():
    assert not RUNTIME.exists(),'Audit existing state explicitly;never restart a missing observation handle'
    for path,digest in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'input_dependencies.json').items():assert sha(path)==digest,path
    protocol=read(HERE/'protocol.json');manifest=read(HERE/'manifest.json')
    RUNTIME.mkdir();corpus=RUNTIME/'corpus';corpus.mkdir()
    for name in ['SIGINT','SIGTERM']:signal.signal(getattr(signal,name),on_signal)
    command='PYTHONPATH=agent .venv/bin/python '+str(Path(__file__).resolve())
    save(RUNTIME/'process.json',dict(pid=os.getpid(),started_at=now(),command=command,role='source_input_research_only'))
    counts=Counter();reasons=Counter();http=Counter();reuse=0;headers_multi=0;raw_bytes=0
    started=time.monotonic();stopped=None;committed=size(HERE)
    progress=dict(pid=os.getpid(),attempted=0,total=len(manifest['events']),counts={},reasons={},
                  new_HTTP_status_counts={},successful_source_reuses=0,multi_filer_headers_admitted=0,
                  raw_source_bytes=0,committed_study_bytes=committed,updated_at=now(),elapsed_seconds=0.)
    save(RUNTIME/'progress.json',progress)
    for event in manifest['events']:
        if STOP_SIGNAL is not None:stopped='requested_signal_'+str(STOP_SIGNAL);break
        directory=corpus/(event['cik']+'__'+event['accession']);directory.mkdir()
        result=dict(event=event,status='unknown',started_at=now(),policy_association_admitted=False)
        try:
            if not event['ready_for_source_review']:
                result['reason']='metadata_unknown:'+','.join(event['reasons'])
            else:
                header=stage(directory,'header',filing_header_url(event['cik'],event['accession']),protocol,manifest['sources'],committed)
                proof=admit_policy_header(header,event=event,allow_exact_coregistrant=True)
                result['header_admission']=proof
                headers_multi+=int(proof['source_has_multiple_filers'])
                body=stage(directory,'primary',event['source_url'],protocol,manifest['sources'],committed)
                admitted=admit_policy_document(header,body,event=event,allow_exact_coregistrant=True)
                review=policy_review_hits(admitted['visible_text'])
                save(directory/'admission.json',admitted);save(directory/'review_hits.json',review)
                result.update(status='primary_source_ready_for_semantic_review',
                              source_sha256=admitted['document_sha256'],keyword_hits=review['keyword_hit_count'])
        except CaptureStop as error:stopped=str(error);result['reason']=stopped
        except Exception as error:result['reason']=type(error).__name__+': '+str(error)[:500]
        result['completed_at']=now();save(directory/'result.json',result)
        try:
            for receipt_path in sorted(directory.glob('*.receipt.json')):
                receipt=read(receipt_path);archive_new_capture(receipt,owned_directory=directory)
                if receipt['new_HTTP']:http[str(receipt['status_code'])]+=1
                else:reuse+=1
                raw_bytes+=receipt['bytes']
        except Exception as error:
            stopped='storage_verification_failed:'+type(error).__name__+': '+str(error)[:200]
            save(directory/'storage_failure.json',dict(reason=stopped,at=now()))
        counts[result['status']]+=1
        if'reason'in result:reasons[result['reason']]+=1
        committed+=size(directory)
        attempted=sum(counts.values())
        if attempted%100==0:
            committed=size(HERE)
            if committed>protocol['storage']['maximum_study_bytes']:stopped='study_size_limit'
        progress=dict(pid=os.getpid(),attempted=attempted,total=len(manifest['events']),counts=dict(counts),reasons=dict(reasons),
                      new_HTTP_status_counts=dict(http),successful_source_reuses=reuse,multi_filer_headers_admitted=headers_multi,
                      raw_source_bytes=raw_bytes,committed_study_bytes=committed,updated_at=now(),elapsed_seconds=time.monotonic()-started)
        save(RUNTIME/'progress.json',progress)
        if attempted%25==0:print(attempted,dict(counts),'HTTP',sum(http.values()),'reuse',reuse,flush=True)
        if stopped:break
    save(RUNTIME/'terminal.json',dict(**progress,status='stopped'if stopped else'complete',stop_reason=stopped,
                                    unattempted=len(manifest['events'])-sum(counts.values()),completed_at=now(),
                                    new_FA=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('TERMINAL',read(RUNTIME/'terminal.json'),flush=True)


if __name__=='__main__':main()
