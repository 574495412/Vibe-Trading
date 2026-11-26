"""Archive raw SEC submissions and issuer/exchange legal documents."""
from datetime import datetime, timezone
from pathlib import Path
import re

from bs4 import BeautifulSoup
import requests

from backtest.loaders._http import throttled_get
from backtest.loaders.sec_edgar_client import _user_agent
from common import HERE, save, sha

ISSUERS={'ATVI':('718877','2023-10-13'),'JNPR':('1043604','2025-07-02'),
         'HOLX':('859737','2026-04-07'),'SEE':('1012100','2026-04-09')}
URLS={
    'ATVI_completion':'https://www.sec.gov/Archives/edgar/data/718877/000110465923108985/tm2328253d1_8k.htm',
    'HOLX_completion':'https://www.sec.gov/Archives/edgar/data/859737/000119312526144632/d135035d8k.htm',
    'HOLX_nasdaq':'https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-222',
    'HOLX_release':'https://www.hologic.com/about/press-release/blackstone-and-tpg-complete-acquisition-hologic',
    'SEE_release':'https://www.sec.gov/Archives/edgar/data/1012100/000119312526148959/d86788dex991.htm',
    'SEE_issuer':'https://sealedair.gcs-web.com/news-releases/news-release-details/sealed-air-announces-completion-acquisition-cdr',
}


def fetch(out,name,url):
    receipt=dict(url=url,captured_utc=datetime.now(timezone.utc).isoformat())
    try:
        response=(throttled_get(url,host_key='sec',min_interval=1.,headers={'User-Agent':_user_agent()},timeout=22)
                  if url.split('/')[2].endswith('sec.gov') else requests.get(url,timeout=20))
        path=out/(name+('.json' if url.endswith('.json') else '.html'))
        path.write_bytes(response.content)
        receipt.update(path=str(path),http=response.status_code,sha256=sha(path),bytes=path.stat().st_size)
        if path.suffix=='.html' and response.ok:
            soup=BeautifulSoup(response.content,'html.parser')
            path.with_suffix('.txt').write_text(re.sub(r'\s+',' ',' '.join(soup.stripped_strings)))
    except requests.RequestException as exc:
        receipt['error']=str(exc)
    return receipt


def main():
    out=HERE/'runtime/merger_sources'
    out.mkdir(parents=True)
    sources={}
    rows={}
    for name,(cik,day) in ISSUERS.items():
        row=fetch(out,name+'_index',f'https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json')
        sources[name+'_index']=row
        if row.get('http')!=200:
            continue
        import json
        d=json.loads(Path(row['path']).read_text())['filings']['recent']
        rows[name]=[{k:d[k][i] for k in ('accessionNumber','filingDate','acceptanceDateTime','primaryDocument','form','items')}
                    for i,filing in enumerate(d['filingDate']) if day<=filing<=day[:8]+str(int(day[-2:])+2).zfill(2)
                    and d['form'][i]=='8-K']
        for i,filing in enumerate(rows[name]):
            if '2.01' not in filing['items']:
                continue
            accession=filing['accessionNumber'].replace('-','')
            url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{filing['primaryDocument']}"
            sources[name+'_close']=fetch(out,name+'_close',url)
            filing['source_name']=name+'_close'
    for name,url in URLS.items():
        if not (name.endswith('_completion') and name.split('_')[0]+'_close' in sources):
            sources[name]=fetch(out,name,url)
    save(HERE/'merger_sources.json',dict(sources=sources,filing_rows=rows))
    print({k:(v.get('http'),v.get('bytes')) for k,v in sources.items()},flush=True)
    print(rows,flush=True)


if __name__=='__main__':
    main()
