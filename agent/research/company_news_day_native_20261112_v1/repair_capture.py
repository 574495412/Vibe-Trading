"""Correct source identity/selected-field admission from unchanged archive bytes.
No economic rules or financial outcomes exist in this source admission study.
"""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import hashlib,json
from datetime import datetime,timezone
import pandas as pd
from backtest.loaders._http import throttled_get
from backtest.loaders.gdelt_news import parse_gkg_zip,complete_gkg_coverage
H=Path(__file__).resolve().parent

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def main():
    plan=json.loads((H/'source_admission_correction_plan.json').read_text())
    for p,v in plan['source_hashes'].items():assert sha(p)==v,p
    original=json.loads((H/'capture_completion.json').read_text());out=H/'runtime_capture_v3';out.mkdir();(out/'metadata').mkdir();(out/'failed_selected_fields').mkdir()
    results=[]
    def process(old):
        stamp=pd.Timestamp(old['batch_at']);label=stamp.strftime('%Y%m%d%H%M%S');row=dict(old)
        if old['parse_status']=='ok':
            path=Path(old['metadata_path']);assert sha(path)==old['metadata_sha256'];frame=pd.read_parquet(path);raw_ids=frame.record_id.copy()
            frame['provider_record_id']=raw_ids
            frame['record_id']=[hashlib.sha256((url+'#'+digest).encode()).hexdigest() for url,digest in zip(frame.source_url,frame.record_sha256,strict=True)]
            assert frame.record_id.is_unique
            row.update(admission_method='Same accepted metadata;exact unchanged source fields;primary identity migration only',raw_rows=len(frame),provider_id_collisions=0,exact_duplicate_rows=0,unused_field_encoding_error_rows=0)
        else:
            row.pop('error',None);row.pop('error_type',None)
            try:
                response=throttled_get(old['url'],host_key='gdelt_research',min_interval=1.,stream=True,timeout=(10,30));body=bytearray()
                for part in response.iter_content(65536):
                    body.extend(part)
                    if len(body)>16000000:raise ValueError('Original compressed-byte cap exceeded')
                row['verification_http_status']=response.status_code;digest=hashlib.sha256(body).hexdigest();row['verification_archive_sha256']=digest
                assert response.status_code==200 and digest==old['archive_sha256'],'Original archive changed;no substitution'
                try:frame=parse_gkg_zip(bytes(body),stamp,source_url=old['url'])
                except Exception:
                    raw=out/'failed_selected_fields'/(label+'.zip');raw.write_bytes(body);row['diagnostic_raw_path']=str(raw);raise
                row.update(parse_status='ok',rows=len(frame),admission_method='Corrected native parser on SHA-identical re-fetched source',**frame.attrs)
            except Exception as error:row.update(parse_status='error',error_type=type(error).__name__,error=str(error));return row
        path=out/'metadata'/(label+'.parquet');frame.to_parquet(path,index=False);row.update(metadata_path=str(path),metadata_sha256=sha(path),rows=len(frame))
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=[pool.submit(process,r) for r in original['rows']]
        for future in as_completed(pending):
            row=future.result();results.append(row);results.sort(key=lambda r:r['batch_at']);save(H/'repair_progress.json',dict(finished=len(results),expected=96,successful=sum(r['parse_status']=='ok' for r in results),rows=results))
            print('CORRECTED',len(results),row['batch_at'],row['parse_status'],row['rows'],row.get('error',''),flush=True)
    coverage=complete_gkg_coverage(pd.DataFrame(results),plan['coverage_start_at'],plan['coverage_end_at'])
    for p,v in plan['source_hashes'].items():assert sha(p)==v,p
    save(H/'capture_repair_completion.json',dict(status='terminal',coverage=coverage,rows=results,original_failures_retained=True,unchanged_original_archive_hashes=True,metadata_only=True,financial_results=False))
    print('CORRECTION_COMPLETE',coverage,flush=True)

if __name__=='__main__':main()
