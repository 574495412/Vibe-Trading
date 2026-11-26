"""Capture Dayforce legal terms, venue suspension and timestamped issuer wire."""
from datetime import datetime, timezone
from pathlib import Path
import re

from bs4 import BeautifulSoup
import requests

from backtest.loaders._http import throttled_get
from backtest.loaders.sec_edgar_client import _user_agent
from common import HERE, save, sha

URLS={
    'completion':'https://www.sec.gov/Archives/edgar/data/1725057/000114036126003628/ef20064744_8k.htm',
    'exchange':'https://www.sec.gov/Archives/edgar/data/1725057/000087666126000087/ruleprovisionnotice.htm',
    'issuer_wire':'https://www.globenewswire.com/news-release/2026/02/04/3232075/0/en/Thoma-Bravo-Completes-Acquisition-of-Dayforce.html',
}


def main():
    out=HERE/'runtime/dayforce_sources_v1'
    out.mkdir()
    sources={}
    for name,url in URLS.items():
        response=(throttled_get(url,host_key='sec',min_interval=1.,headers={'User-Agent':_user_agent()},timeout=25)
                  if name in ('completion','exchange') else requests.get(url,timeout=25))
        path=out/(name+'.html')
        path.write_bytes(response.content)
        sources[name]=dict(url=url,path=str(path),http=response.status_code,sha256=sha(path),
                           bytes=path.stat().st_size,captured_utc=datetime.now(timezone.utc).isoformat())
    save(HERE/'dayforce_sources.json',sources)
    for name,row in sources.items():
        assert row['http']==200,(name,row['http'])
        path=Path(row['path'])
        raw=path.read_text()
        text=' '.join(BeautifulSoup(raw,'html.parser').stripped_strings)
        path.with_suffix('.txt').write_text(text)
        if name=='completion':
            assert 'On February 4, 2026' in text and 'completed its previously announced acquisition' in text and '$70.00' in text
        if name=='exchange':
            assert 'USD 70.00' in text and re.search(r'suspended from trading on February 0?4, 2026',text)
        if name=='issuer_wire':
            assert 'February 04, 2026 08:50 ET' in text and '2026-02-04T13:50:00Z' in raw
            assert 'US$70.00 per share in cash' in text
    print('DAYFORCE PRIMARY SOURCES',len(sources),'USD70; 08:50 ET issuer timestamp')


if __name__=='__main__':
    main()
