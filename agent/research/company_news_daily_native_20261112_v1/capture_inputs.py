"""Capture frozen42daily snapshots and prepare source counts in native owners."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from datetime import datetime,timezone
import json,shutil
import pandas as pd
from common import HERE,ROOT,read,save,sha
from backtest.loaders._http import throttled_get
from backtest.loaders.gdelt_daily_news import frozen_name_daily_inputs

def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
    plan=read(HERE/'daily_source_plan.json');assert plan['expected']==len(plan['rows'])==42
    out=HERE/'runtime/daily_inputs';out.mkdir();(out/'archives').mkdir();(out/'features').mkdir();(out/'selected').mkdir()
    old=Path(next(p for p in protocol['inputs'] if p.endswith('dated_anchor_candidate_aliases.csv')))
    aliases=pd.read_csv(old,dtype=str)[['alias','symbol','cik','known_at','source_url','source_sha256']];aliases.to_csv(out/'frozen2022_aliases.csv',index=False)
    codes=list(pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:]);assert len(aliases)==495 and set(aliases.symbol)==set(codes)
    probes={r['url']:r for r in read(HERE/'source_probe_receipts.json')};rows=[]
    def one(record):
        day=record['source_day'];label=day.replace('-','');url='https://data.gdeltproject.org/gkg/'+label+'.gkg.csv.zip';row=dict(record,url=url,http_status=0,status='unknown',rows=0)
        try:
            if url in probes and probes[url]['status']==200:
                p=Path(probes[url]['path']);assert sha(p)==probes[url]['sha256'];body=p.read_bytes();row.update(http_status=200,request_reused=True)
            else:
                if shutil.disk_usage(HERE).free<protocol['daily_parameters']['minimum_free_bytes']:raise ValueError('Frozen free-space floor;not a data-quality zero')
                response=throttled_get(url,host_key='gdelt_daily_research',min_interval=1.,stream=True,timeout=(10,30));body=bytearray()
                row.update(http_status=response.status_code,request_reused=False,retrieved_at=datetime.now(timezone.utc).isoformat())
                for part in response.iter_content(65536):
                    body.extend(part)
                    if len(body)>protocol['daily_parameters']['maximum_compressed_bytes']:raise ValueError('Frozen accepted compressed archive cap exceeded')
                body=bytes(body)
                row['last_modified']=response.headers.get('Last-Modified')
            if row['http_status']!=200:raise ValueError('Non-200 archive;no retry,date or feed substitution')
            path=out/'archives'/(label+'.zip');path.write_bytes(body);row.update(archive_path=str(path),archive_sha256=sha(path),bytes=len(body))
            result=frozen_name_daily_inputs(body,pd.Timestamp(day),aliases,source_url=url)
            feature=out/'features'/(label+'.csv');result['features'].reindex(codes).to_csv(feature)
            selected=out/'selected'/(label+'.parquet');result['selected'].to_parquet(selected,index=False)
            row.update(status='ok',feature_path=str(feature),feature_sha256=sha(feature),selected_path=str(selected),selected_sha256=sha(selected),audit=result['audit'],rows=result['audit']['source_rows'])
        except Exception as error:row.update(error_type=type(error).__name__,error=str(error))
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in as_completed([pool.submit(one,r) for r in plan['rows']]):
            row=future.result();rows.append(row);rows.sort(key=lambda r:r['decision']);save(HERE/'capture_progress.json',dict(expected=42,finished=len(rows),successful=sum(r['status']=='ok' for r in rows),status='running',rows=rows));print('DAY',len(rows),row['source_day'],row['http_status'],row['status'],row.get('error',''),flush=True)
    save(HERE/'capture_completion.json',dict(status='terminal',expected=42,attempts=len(rows),successful=sum(r['status']=='ok' for r in rows),rows=rows,financial_returns=False))
    print('DAILY_CAPTURE_COMPLETE',sum(r['status']=='ok' for r in rows),'of42',flush=True)

if __name__=='__main__':main()
