"""Capture all-member Tencent unadjusted daily prices without executing source code."""
from __future__ import annotations
import argparse,concurrent.futures,datetime as dt,hashlib,json
from pathlib import Path
import pandas as pd
import requests

ROOT=Path(__file__).resolve().parent

def capture(output,end,cache=None):
    p=json.loads((ROOT/'protocol.json').read_text())
    if output.exists():raise FileExistsError('New snapshot directory required')
    output.mkdir(parents=True)
    def one(symbol):
        sec='hk'+symbol.removesuffix('.HK').zfill(5); rows=[]; files=[]
        try:
            for year in range(2016,int(end[:4])+1):
                begin=f'{year}-01-01';finish=min(end,f'{year+1}-01-01')
                if begin>=finish:continue
                params={'param':f'{sec},day,{begin},{(pd.Timestamp(finish)-pd.Timedelta(days=1)).date()},640,'}
                name=f'{symbol}_{year}.json';cached=cache/name if cache else None
                source={'file':name,'request_params':params}
                if cached and cached.is_file() and year<int(end[:4]):
                    body=cached.read_bytes();source.update(reused_from=str(cached),source_capture_manifest=str(cache/'manifest.json'))
                else:
                    source['requested_at']=dt.datetime.now(dt.timezone.utc).isoformat()
                    response=requests.get('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',params=params,timeout=30)
                    body=response.content
                    source.update(url=response.url,http_status=response.status_code,
                                  received_at=dt.datetime.now(dt.timezone.utc).isoformat())
                    if response.status_code!=200:
                        (output/name).write_bytes(body)
                        files.append(source|{'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)})
                        response.raise_for_status()
                (output/name).write_bytes(body)
                parsed=json.loads(body)
                if parsed.get('code')!=0:raise ValueError('Source response error')
                values=parsed['data'][sec]['day']
                rows.extend(r[:6] for r in values if begin<=r[0]<finish)
                files.append(source|{'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)})
            f=pd.DataFrame(rows,columns=['date','open','close','high','low','volume']).set_index('date').astype(float)
            if not f.index.is_unique or not f.index.is_monotonic_increasing:raise ValueError('Bad ordering/duplicate')
            file=symbol+'.csv';f.to_csv(output/file)
            return {'symbol':symbol,'status':'captured_unadmitted','rows':len(f),'first':f.index[0],'last':f.index[-1],
                    'csv_sha256':hashlib.sha256((output/file).read_bytes()).hexdigest(),'sources':files}
        except Exception as e:return {'symbol':symbol,'status':'unavailable','error':str(e),'sources':files}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:r=list(pool.map(one,p['members']+[p['benchmark']]))
    result={'generated_at':dt.datetime.now(dt.timezone.utc).isoformat(),'end_exclusive':end,'symbols':r,'orders_enabled':False}
    (output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps([{k:v for k,v in x.items() if k!='sources'} for x in r],indent=2))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,required=True);a.add_argument('--end',required=True);a.add_argument('--cache',type=Path)
    args=a.parse_args();capture(args.output,args.end,args.cache)
