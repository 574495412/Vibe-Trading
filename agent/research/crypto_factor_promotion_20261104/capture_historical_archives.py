"""Download pinned official GitHub package and Binance monthly spot ZIPs.

No downloaded code is executed. Preserve HTTP bytes, SHA256 sidecars, timestamps,
and historical microsecond precision before emitting normalized daily bars.
"""
from __future__ import annotations
import argparse
import calendar
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import zipfile

import requests

SYMBOLS=['BTCUSDT','ETHUSDT']
MONTHS=['2024-12']+[f'{year}-{month:02d}' for year in [2025,2026] for month in range(1,13 if year==2025 else 11)]


def now():return datetime.now(timezone.utc).isoformat()
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,obj):
    with Path(path).open('x') as stream:json.dump(obj,stream,indent=2,allow_nan=False);stream.write('\n')


def fetch(raw,name,url):
    receipt={'requested_at_utc':now(),'url':url,'file':name}
    try:
        response=requests.get(url,headers={'User-Agent':'quant-research-public-data/1.0'},timeout=40)
        (raw/name).write_bytes(response.content)
        receipt.update(received_at_utc=now(),final_url=response.url,http_status=response.status_code,
                       bytes=len(response.content),sha256=sha(raw/name))
        response.raise_for_status();receipt['status']='downloaded'
    except Exception as exc:receipt.update(status='failed',error=f'{type(exc).__name__}: {exc}')
    write(raw/(name+'.receipt.json'),receipt)
    return receipt


def parse_month(path,symbol,month):
    """Strict complete UTC month; preserve source decimal strings and timestamps."""
    with zipfile.ZipFile(path) as archive:
        expected=f'{symbol}-1d-{month}.csv'
        if archive.namelist()!=[expected]:raise ValueError('Unexpected ZIP member')
        if archive.getinfo(expected).file_size>2_000_000:raise ValueError('Oversized daily archive')
        body=archive.read(expected)
    rows=list(csv.reader(io.StringIO(body.decode('utf-8-sig'))))
    year,m=map(int,month.split('-'));expected_count=calendar.monthrange(year,m)[1]
    if len(rows)!=expected_count:raise ValueError('Incomplete month; do not fill gaps')
    normalized=[]
    for day,row in enumerate(rows,1):
        if len(row)!=12:raise ValueError('Unexpected kline columns')
        start,finish=int(row[0]),int(row[6]);unit='us' if start>=10**15 else 'ms';scale=1_000_000 if unit=='us' else 1000
        expected_open=int(datetime(year,m,day,tzinfo=timezone.utc).timestamp())*scale
        if start!=expected_open or finish!=start+86400*scale-1:raise ValueError('Bad open/close timestamp or mixed units')
        o,h,l,c,v=map(Decimal,row[1:6])
        if not all(x.is_finite() and x>0 for x in [o,h,l,c,v]) or l>min(o,c) or h<max(o,c) or l>h:raise ValueError('Invalid price/volume')
        if Decimal(row[7])<=0 or int(row[8])<=0:raise ValueError('No observed quote volume or trades')
        normalized.append({'date':f'{month}-{day:02d}','open':row[1],'high':row[2],'low':row[3],
                           'close':row[4],'volume':row[5],'quote_volume':row[7],'trades':int(row[8]),
                           'source_open_time':start,'source_close_time':finish,'source_time_unit':unit})
    return normalized,hashlib.sha256(body).hexdigest()


def main(output):
    output=output.resolve();output.mkdir(parents=True,exist_ok=False);raw=output/'raw';raw.mkdir()
    write(output/'registration.json',{'registered_at_utc':now(),'script_sha256':sha(__file__),
        'source_order':['official GitHub commit/package','official Binance monthly ZIP and CHECKSUM'],
        'symbols':SYMBOLS,'months':MONTHS,'data_range':['2024-12-01','2026-11-01'],
        'intended_execution_window':['2025-01-01','2026-10-31'],
        'evidence':'Retrospective current-vintage official archives; not contemporaneously captured forecasts.',
        'orders_enabled':False,'admitted':False})
    commit_receipt=fetch(raw,'github_commit.json','https://api.github.com/repos/binance/binance-public-data/commits/master')
    if commit_receipt['status']!='downloaded':raise ValueError('GitHub commit fetch failed')
    commit=json.loads((raw/'github_commit.json').read_text())['sha']
    if len(commit)!=40 or any(c not in '0123456789abcdef' for c in commit):raise ValueError('Invalid commit')
    package=fetch(raw,'github_package.zip',f'https://codeload.github.com/binance/binance-public-data/zip/{commit}')
    if package['status']!='downloaded':raise ValueError('GitHub package fetch failed')
    with zipfile.ZipFile(raw/'github_package.zip') as z:
        prefix='binance-public-data-'+commit+'/'
        readme=z.read(prefix+'README.md');(output/'upstream_README.md').write_bytes(readme)
    github={'commit':commit,'commit_response':commit_receipt,'package':package,'readme_sha256':sha(output/'upstream_README.md'),'downloaded_code_executed':False}
    write(output/'github_package_receipt.json',github)
    def one(job):
        symbol,month=job;name=f'{symbol}-1d-{month}.zip';base=f'https://data.binance.vision/data/spot/monthly/klines/{symbol}/1d/{name}'
        archive=fetch(raw,name,base);check=fetch(raw,name+'.CHECKSUM',base+'.CHECKSUM')
        result={'symbol':symbol,'month':month,'archive':archive,'checksum':check}
        try:
            if archive['status']!='downloaded' or check['status']!='downloaded':raise ValueError('Missing ZIP/checksum')
            fields=(raw/(name+'.CHECKSUM')).read_text().strip().split()
            if len(fields)!=2 or fields[1].lstrip('*')!=name or fields[0]!=archive['sha256']:raise ValueError('Checksum sidecar mismatch')
            bars,csv_sha=parse_month(raw/name,symbol,month)
            result.update(status='checksum_and_month_grid_pass',rows=len(bars),csv_sha256=csv_sha,time_units=sorted({b['source_time_unit'] for b in bars}))
        except Exception as exc:result.update(status='failed',error=f'{type(exc).__name__}: {exc}');bars=[]
        return result,bars
    with ThreadPoolExecutor(max_workers=4) as pool:
        captured=list(pool.map(one,[(s,m) for s in SYMBOLS for m in MONTHS]))
    manifest={'completed_at_utc':now(),'github':github,'archives':[x[0] for x in captured],
              'orders_enabled':False,'historical_vintage_certified':False}
    write(output/'manifest.json',manifest)
    failed=[x[0] for x in captured if x[0]['status']=='failed']
    if failed:
        print(json.dumps({'archives':len(captured),'failed':[{k:v for k,v in x.items() if k not in ['archive','checksum']} for x in failed]}));raise ValueError('Incomplete archive capture')
    derived=output/'derived';derived.mkdir()
    outputs=[]
    for symbol in SYMBOLS:
        bars=[b for result,rows in captured if result['symbol']==symbol for b in rows]
        if len({b['date'] for b in bars})!=len(bars):raise ValueError('Duplicate normalized day')
        path=derived/(symbol+'.csv')
        with path.open('x') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(bars[0]));writer.writeheader();writer.writerows(bars)
        outputs.append({'symbol':symbol,'rows':len(bars),'first':bars[0]['date'],'last':bars[-1]['date'],'csv_sha256':sha(path)})
    write(output/'data_quality.json',{'all_months_verified':True,'archives':len(captured),'symbols':outputs,
          'verification':'Exact official ZIP CHECKSUM; every calendar day and 12-column OHLCV clock checked. Does not prove historical rule vintages, publication times or fills.'})
    print(json.dumps({'archives':len(captured),'github_commit':commit,'data':outputs}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    main(parser.parse_args().output)
