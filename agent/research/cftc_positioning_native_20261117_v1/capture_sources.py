from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,requests
from bs4 import BeautifulSoup
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def main():
 assert not(HERE/'source_plan.json').exists()
 urls=[('qc_docs','https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/commodity-futures-trading-commission/commitments-of-traders'),('cftc_index','https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm'),('cftc_announcements','https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm'),('cftc_schedule','https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm'),('qc_doc_commit','https://api.github.com/repos/QuantConnect/Documentation/commits/master'),('qc_cftc_repository_search','https://api.github.com/search/repositories?q=org%3AQuantConnect%20CFTC')]
 save(HERE/'source_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),scope='Original data/method/clock source discovery without positions/states/returns;no unauthenticated paid-dataset substitute or liveorders.',sources=urls,max_bytes_each=8*1024**2,retries=0,orders=0))
 refs=HERE/'references';refs.mkdir();receipts=[]
 for name,url in urls:
  rec=dict(name=name,url=url,requested_at=datetime.now(timezone.utc).isoformat())
  try:
   r=requests.get(url,timeout=35,stream=True);body=b''
   for chunk in r.iter_content(65536):
    body+=chunk
    if len(body)>8*1024**2:raise ValueError('Boundedsource')
   p=refs/(name+('.json'if'api.github.com'in url else'.html'));p.write_bytes(body)
   rec.update(status=r.status_code,final_url=r.url,path=str(p),sha256=sha(p),bytes=len(body),complete=True)
  except Exception as error:rec.update(complete=False,error=repr(error))
  receipts.append(rec);save(HERE/'source_receipts.json',receipts);print(name,rec.get('status'),rec.get('bytes'),flush=True)
 save(HERE/'source_capture_complete.json',dict(sources=len(receipts),status='terminal',newpositionfiles=0,orders=0))
 if (refs/'qc_cftc_repository_search.json').exists():
  print('REPOS',[(r['full_name'],r['default_branch'])for r in read(refs/'qc_cftc_repository_search.json').get('items',[])])
 if (refs/'qc_doc_commit.json').exists():print('DOC_COMMIT',read(refs/'qc_doc_commit.json').get('sha'))
 for n in ['cftc_index','cftc_announcements']:
  path=refs/(n+'.html')
  if not path.exists():continue
  soup=BeautifulSoup(path.read_bytes(),'html.parser')
  if n=='cftc_index':
   print('LEGACY_LINKS',[(a.get_text(' ',strip=True),a.get('href'))for a in soup.select('a[href]')if any(k in a.get('href','')for k in ['deacot202','deafut202'])][:14])

if __name__=='__main__':main()
