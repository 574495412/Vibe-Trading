"""Bounded historical source feasibility; not factor selection or account evidence."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import csv,hashlib,io,json,zipfile
import requests
H=Path(__file__).resolve().parent
urls=['https://data.gdeltproject.org/gdeltv2/'+s+'.gkg.csv.zip' for s in ['20240131210000','20250630210000','20260930210000']]
urls.append('https://data.gdeltproject.org/documentation/GDELT-Global_Knowledge_Graph_Codebook-V2.1.pdf')
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
plan=H/'capture_plan.json'
assert not plan.exists()
save(plan,dict(frozen_at=datetime.now(timezone.utc).isoformat(),urls=urls,purpose='Three fixed historical batch probes and official field contract,not representative coverage',maximum_bytes_each=16000000,return_calculation=False,issuer_mapping=False,admitted_as_factor_data=False))
raw=H/'runtime';raw.mkdir(exist_ok=False)
def one(url):
    result=dict(url=url,retrieved_at=datetime.now(timezone.utc).isoformat())
    try:
        response=requests.get(url,stream=True,timeout=(10,30));body=bytearray()
        for part in response.iter_content(65536):
            body.extend(part)
            if len(body)>16000000:raise ValueError('Source exceeds frozen size cap')
        path=raw/url.rsplit('/',1)[-1];path.write_bytes(body)
        result.update(status=response.status_code,path=str(path),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),headers={k:response.headers[k] for k in ['Last-Modified','Content-Type','Content-Length'] if k in response.headers})
        if response.status_code==200 and url.endswith('.zip'):
            archive=zipfile.ZipFile(io.BytesIO(body));assert len(archive.namelist())==1
            text=archive.read(archive.namelist()[0]).decode('utf-8');rows=list(csv.reader(io.StringIO(text),delimiter='\t',quoting=csv.QUOTE_NONE))
            widths=sorted(set(len(r) for r in rows));assert widths==[27],widths
            stamp=url.rsplit('/',1)[-1][:14];assert all(r[1]==stamp and r[0].startswith(stamp+'-') for r in rows)
            records=[]
            for row in rows:
                assert row[2]=='1' # web source-collection identifier
                parts=row[15].split(',');tone=float(parts[0]);assert -100<=tone<=100
                records.append(dict(gkg_record_id=row[0],gkg_date=row[1],source=row[3],document_url=row[4],organizations=row[13],enhanced_organizations=row[14],document_tone=tone))
            with (raw/(stamp+'_metadata.csv')).open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
            result.update(rows=len(rows),column_widths=widths,unique_article_urls=len(set(r['document_url'] for r in records)),rows_with_organizations=sum(bool(r['organizations']) for r in records),rows_with_enhanced_organizations=sum(bool(r['enhanced_organizations']) for r in records),all_date_equal_batch_stamp=True,sample_records=records[:2])
    except Exception as exc:result.update(error=str(exc))
    return result
with ThreadPoolExecutor(max_workers=3) as pool:receipts=list(pool.map(one,urls))
save(H/'capture_receipts.json',receipts)
save(H/'admission_result.json',dict(successful_historical_batches=sum(r.get('rows',0)>0 for r in receipts),captured_article_metadata_rows=sum(r.get('rows',0) for r in receipts),complete_window_coverage=False,article_publication_time_independently_verified=False,historical_file_first_seen_certified=False,dated_issuer_mapping=False,company_specific_sentiment=False,admitted_as_factor_data=False,new_return_evidence=False,limitations=['Three probes do not measure corpus completeness','HTTP failure is an unknown batch,not zero news','GKG date and batch id require separate availability verification','Document-wide dictionary tone is not issuer-specific financial sentiment','Organization strings do not establish dated issuer/ticker identity','No current LLM applied retroactively and no full-text model admitted']))
print(json.dumps([{k:v for k,v in r.items() if k not in ['sample_records','headers']} for r in receipts],indent=2),flush=True)
