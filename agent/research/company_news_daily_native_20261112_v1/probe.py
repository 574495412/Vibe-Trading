"""Bounded official daily-feed feasibility;not a factor or account study."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,io,zipfile,collections
from backtest.loaders._http import throttled_get
H=Path(__file__).resolve().parent
urls=['https://data.gdeltproject.org/gkg/'+d+'.gkg.csv.zip' for d in ['20230330','20250630','20260929']]
(H/'source_probe_plan.json').write_text(json.dumps(dict(frozen_at=datetime.now(timezone.utc).isoformat(),urls=urls,maximum_compressed_bytes=72000000,retries=0,purpose='Check official daily compatibility feed to avoid thousands of15minute archive requests;do not assume equivalence',factor_scores_or_returns=False),indent=2)+'\n')
out=H/'runtime/probes';out.mkdir(parents=True);receipts=[]
for url in urls:
    row=dict(url=url,retrieved_at=datetime.now(timezone.utc).isoformat())
    try:
        r=throttled_get(url,host_key='gdelt_research',min_interval=1.,stream=True,timeout=(10,30));body=bytearray()
        for b in r.iter_content(65536):
            body.extend(b)
            if len(body)>72000000:raise ValueError('Frozen accepted source-byte cap exceeded')
        path=out/url.rsplit('/',1)[-1];path.write_bytes(body);row.update(status=r.status_code,path=str(path),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),headers=dict((k,r.headers[k]) for k in ['Last-Modified','Content-Type'] if k in r.headers))
        if r.status_code==200:
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                members=z.infolist();assert len(members)==1 and members[0].file_size<=512*1024*1024;content=z.read(members[0])
            lines=content.split(b'\n');rows=[line.removesuffix(b'\r').split(b'\t') for line in lines if line]
            row.update(rows=len(rows),width_counts=dict(collections.Counter(map(len,rows))),first_rows=[[v.decode('utf-8',errors='backslashreplace')[:180] for v in values] for values in rows[:2]])
    except Exception as error:row.update(error_type=type(error).__name__,error=str(error))
    receipts.append(row);(H/'source_probe_receipts.json').write_text(json.dumps(receipts,indent=2,ensure_ascii=False)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
