"""Primary issuer/regulator supplements for alias and receivership review."""
from datetime import datetime,timezone
from pathlib import Path
import time
import requests
from .source_package import HERE,read,save,sha

SOURCES={
 'BNY_ticker_announcement':'https://www.bny.com/corporate/global/en/about-us/newsroom/press-release/bny-announces-planned-change-of-stock-ticker-symbol-to-bny-130465.html',
 'BNY_2026q2':'https://www.sec.gov/Archives/edgar/data/1390777/000139077726000086/bk-20260630.htm',
 'MMC_2025annual':'https://www.sec.gov/Archives/edgar/data/62709/000006270926000022/mrsh-20251231.htm',
 'Everest_ticker_announcement':'https://investors.everestglobal.com/news/news-details/2023/Everest-to-Rebrand-Company-Name-and-NYSE-Ticker-to-Reflect-its-Evolution-Global-Growth-and-Diversification-Strategy/default.aspx',
 'Everest_2023q2':'https://www.sec.gov/Archives/edgar/data/1095073/000109507323000039/eg-20230630.htm',
 'FRC_receivership':'https://www.fdic.gov/resources/resolutions/bank-failures/failed-bank-list/first-republic.html',
 'SBNY_receivership':'https://www.fdic.gov/news/press-releases/2023/pr23018.html',
 'JPM_FRC_assets_not_stock':'https://www.sec.gov/Archives/edgar/data/19617/000001961723000304/jpmc2023exhibit99.htm',
}


def run():
    save(HERE/'supplement_capture_plan.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'code_sha256':sha(Path(__file__)),'sources':SOURCES,'orders_enabled':False})
    folder=HERE/'supplements';folder.mkdir(exist_ok=False);out={}
    for name,url in SOURCES.items():
        time.sleep(.4);path=folder/(name+'.html');error=None
        try:
            response=requests.get(url,headers={'User-Agent':'Vibe-Trading public research research@example.com'},timeout=(15,45));body=response.content;status=response.status_code;final=response.url
        except requests.RequestException as exc:body=b'';status=None;final=url;error=str(exc)
        with path.open('xb') as f:f.write(body)
        receipt={'url':url,'final_url':final,'http_status':status,'sha256':sha(path),'bytes':len(body),'file':str(path),
            'captured_at_utc':datetime.now(timezone.utc).isoformat(),'error':error}
        save(folder/(name+'.receipt.json'),receipt);out[name]=receipt
    save(HERE/'supplement_capture.json',{'sources':out,'plan_sha256':sha(HERE/'supplement_capture_plan.json'),'orders_enabled':False})
    print({k:v['http_status'] for k,v in out.items()})


if __name__=='__main__':run()
