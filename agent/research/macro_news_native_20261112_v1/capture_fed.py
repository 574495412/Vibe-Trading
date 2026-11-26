"""Capture original official policy releases; input preparation only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from fractions import Fraction
from pathlib import Path
import re
from urllib.parse import urljoin
import pandas as pd
import requests
from bs4 import BeautifulSoup
from common import HERE,read,save,sha

def rate(value):
    for unicode,fraction in [('¼','-1/4'),('½','-1/2'),('¾','-3/4')]:value=value.replace(unicode,fraction)
    value=value.strip().replace('−','-').replace('–','-')
    if '-' in value:
        whole,part=value.split('-',1);return float(Fraction(whole)+Fraction(part))
    return float(Fraction(value))

def main():
    links=read(HERE/'runtime/sources/fed_calendar_links.json')
    selected=sorted(set(path for path in links if '20221201'<=re.search(r'monetary(\d{8})a',path)[1]<='20260930'))
    folder=HERE/'runtime/fed_releases';folder.mkdir(parents=True,exist_ok=True)
    existing={r['url']:r for r in read(HERE/'fed_source_receipts.json')} if (HERE/'fed_source_receipts.json').exists() else {}
    def capture(path):
        url=urljoin('https://www.federalreserve.gov',path);name=path.rsplit('/',1)[-1]
        target=folder/name
        if url in existing:
            record=dict(existing[url]);assert sha(target)==record['sha256'];content=target.read_bytes()
        else:
            response=requests.get(url,timeout=(8,20));target.write_bytes(response.content);content=response.content
            record=dict(url=url,path=str(target),sha256=sha(target),status=response.status_code,retrieved_at=datetime.now(timezone.utc).isoformat())
        if record['status']!=200:return record
        soup=BeautifulSoup(content,'html.parser');text=' '.join(soup.stripped_strings).replace('‑','-').replace('−','-')
        matched=re.search(r'target range for the federal funds rate (?:by [\d/]+ percentage points? )?(?:at|to) ([\d/¼½¾.\-–]+) to ([\d/¼½¾.\-–]+) percent',text)
        if not matched:
            record['classification']='non_rate_statement_or_unparsed';return record
        lo,hi=matched[1],matched[2]
        lower,upper=rate(lo),rate(hi);assert 0<=lower<upper<=15
        clock=re.search(r'For release at (\d{1,2}):(\d{2})\s*p\.m\.\s+(E[DS]T)',text)
        assert clock,('Missing explicit release clock',url)
        date=re.search(r'monetary(\d{8})a',path)[1]
        published=pd.Timestamp(f'{date[:4]}-{date[4:6]}-{date[6:8]} {int(clock[1])%12+12:02d}:{clock[2]}',tz='America/New_York')
        displayed=soup.select_one('.article__time')
        assert displayed is not None and pd.Timestamp(displayed.get_text(strip=True)).date()==published.date()
        assert published.tzname()==clock[3]
        record.update(classification='rate_statement',published_at=published.isoformat(),lower=lower,upper=upper,target_sentence=matched[0])
        return record
    with ThreadPoolExecutor(max_workers=3) as pool:receipts=list(pool.map(capture,selected))
    save(HERE/'fed_source_receipts.json',receipts)
    rates=[r for r in receipts if r.get('classification')=='rate_statement'];counts={y:sum(pd.Timestamp(r['published_at']).year==y for r in rates) for y in [2022,2023,2024,2025,2026]}
    expected={2022:1,2023:8,2024:8,2025:8,2026:6}
    assert counts==expected,(counts,expected)
    facts=pd.DataFrame(rates).sort_values('published_at');facts.to_csv(HERE/'runtime/fed_rate_facts.csv',index=False)
    save(HERE/'fed_source_verification.json',dict(calendar_source=str(HERE/'runtime/sources/fed_calendar.html'),calendar_sha256=sha(HERE/'runtime/sources/fed_calendar.html'),
        captured_links=len(selected),rate_statements=len(rates),counts_by_year=counts,expected_counts=expected,other_releases=[r for r in receipts if r.get('classification')!='rate_statement'],
        raw_html_preserved=True,publication_clock_explicit_and_dst_checked=True,source_feed_vintage_certified=False,macro_direction_or_return_results_computed=False))
    print('FED_ARCHIVE',counts,flush=True)

if __name__=='__main__':main()
