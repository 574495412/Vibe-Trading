"""Source-only full-day capture with native GKG parser and bounded metadata storage."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import hashlib,json,time
from datetime import datetime,timezone
import pandas as pd
from backtest.loaders._http import throttled_get
from backtest.loaders.gdelt_news import parse_gkg_zip,expected_gkg_batches,complete_gkg_coverage
H=Path(__file__).resolve().parent

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):p=Path(p);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def main():
    plan=json.loads((H/'capture_plan_v2.json').read_text())
    for p,v in plan['source_hashes'].items():assert sha(p)==v,p
    out=H/'runtime_capture_v2';out.mkdir(exist_ok=False);(out/'metadata').mkdir()
    expected=expected_gkg_batches(plan['coverage_start_at'],plan['coverage_end_at'])
    assert len(expected)==96 and [t.isoformat() for t in expected]==plan['expected_batches']
    rows=[];start=datetime.now(timezone.utc).isoformat()
    def fetch(stamp):
        label=stamp.strftime('%Y%m%d%H%M%S');url='https://data.gdeltproject.org/gdeltv2/'+label+'.gkg.csv.zip'
        row=dict(batch_at=stamp.isoformat(),url=url,retrieved_at=datetime.now(timezone.utc).isoformat(),http_status=0,parse_status='error',rows=0,archive_sha256='')
        try:
            response=throttled_get(url,host_key='gdelt_research',min_interval=1.,headers={'User-Agent':'Vibe-Trading historical research'},timeout=(10,30),stream=True)
            row['http_status']=response.status_code;body=bytearray()
            for piece in response.iter_content(65536):
                body.extend(piece)
                if len(body)>plan['maximum_compressed_bytes_per_batch']:raise ValueError('Frozen compressed archive cap exceeded')
            row.update(bytes=len(body),archive_sha256=hashlib.sha256(body).hexdigest(),headers={k:response.headers[k] for k in ['Last-Modified','Content-Length','Content-Type'] if k in response.headers})
            if response.status_code!=200:raise ValueError('Non-200 source;unknown bucket,no automatic retry')
            records=parse_gkg_zip(bytes(body),stamp,source_url=url)
            path=out/'metadata'/(label+'.parquet');records.to_parquet(path,index=False)
            row.update(parse_status='ok',rows=len(records),metadata_path=str(path),metadata_sha256=sha(path),unique_document_urls=int(records.document_url.nunique()),publishers=int(records.publisher.nunique()))
        except Exception as error:row.update(error_type=type(error).__name__,error=str(error))
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(fetch,stamp) for stamp in expected]
        for future in as_completed(futures):
            row=future.result();rows.append(row);rows.sort(key=lambda x:x['batch_at'])
            save(H/'capture_progress.json',dict(started_at=start,status='running',expected=96,finished=len(rows),successful=sum(r['parse_status']=='ok' for r in rows),rows=rows))
            print('BATCH',len(rows),row['batch_at'],row['http_status'],row['parse_status'],row['rows'],flush=True)
    result=complete_gkg_coverage(pd.DataFrame(rows),plan['coverage_start_at'],plan['coverage_end_at'])
    save(H/'capture_completion.json',dict(started_at=start,completed_at=datetime.now(timezone.utc).isoformat(),status='terminal',coverage=result,rows=rows,new_account_returns=False,raw_archives_retained=False,storage_contract='Selected exact metadata columns retained in parquet;whole compressed archive hashes and source URLs allow re-fetch verification;no discarded metadata treated as full text'))
    print('COMPLETE',result,flush=True)

if __name__=='__main__':main()
