"""Capture the completed WRK mixed merger through native SEC transport."""
from datetime import datetime,timezone
import sys
from bs4 import BeautifulSoup
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from backtest.loaders import sec_edgar_client as sec
from backtest.loaders._http import throttled_get

def main():
    out=HERE/'runtime/wrk_sources_v1';out.mkdir(parents=True,exist_ok=False)
    url='https://www.sec.gov/Archives/edgar/data/2005951/000110465924078355/tm2418700d1_8k.htm'
    response=throttled_get(url,host_key='sec',min_interval=max(1.,sec._min_interval()),headers={'User-Agent':sec._user_agent()},timeout=40);path=out/'completion_8k.html';path.write_bytes(response.content)
    receipt=dict(url=url,path=str(path),sha256=sha(path),status=response.status_code,observed_at=datetime.now(timezone.utc).isoformat())
    save(out/'document_receipt.json',receipt);print('DOCUMENT',response.status_code,len(response.content),flush=True)
    assert response.status_code==200
    data=sec.get_submissions('2005951');index=out/'submissions.json';save(index,data);recent=data['filings']['recent'];matches=[{k:v[n] for k,v in recent.items() if isinstance(v,list)} for n,a in enumerate(recent['accessionNumber']) if a=='0001104659-24-078355'];assert len(matches)==1
    save(HERE/'wrk_sources.json',dict(document=receipt,index_path=str(index),index_sha256=sha(index),filing=matches[0],native_sec_throttle=True,raw_request_bypass=False))
    text=' '.join(BeautifulSoup(response.content,'html.parser').get_text(' ',strip=True).split());(out/'completion_readback.txt').write_text(text)
    i=text.find('each share of WestRock Common Stock issued');print('MATCHED_INDEX',matches[0],flush=True);print(text[max(0,i-300):i+800],flush=True)

if __name__=='__main__':main()
