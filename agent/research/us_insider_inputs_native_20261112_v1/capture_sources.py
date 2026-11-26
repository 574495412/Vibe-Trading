"""Pin strategy/reference bytes before extracting insider activity or returns."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,requests
HERE=Path(__file__).resolve().parent

def main():
 receipts=[]
 def capture(name,url):
  path=HERE/'runtime/reference'/name;r=requests.get(url,headers={'User-Agent':'Vibe-Trading/0.1.18 public research'},timeout=25);path.write_bytes(r.content)
  receipt=dict(url=url,path=str(path),status=r.status_code,sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content),captured_at=datetime.now(timezone.utc).isoformat());receipts.append(receipt);(HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');return r
 r=capture('commits.json','https://api.github.com/repos/QuiverQuant/quiver-api-tutorials/commits?path=strategies/insider_buying_monthly.py&per_page=1');assert r.status_code==200
 commit=r.json()[0]['sha'];base='https://raw.githubusercontent.com/QuiverQuant/quiver-api-tutorials/'+commit+'/'
 capture('insider_buying_monthly.py.txt',base+'strategies/insider_buying_monthly.py')
 capture('LICENSE.txt',base+'LICENSE')
 capture('sec_listing.html','https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets')
 capture('sec_readme.pdf','https://www.sec.gov/files/insider_transactions_readme.pdf')
 capture('tutorial.html','https://www.quiverquant.com/tutorial/insiderbuyingstrategy/')
 (HERE/'source_version.json').write_text(json.dumps(dict(repo='QuiverQuant/quiver-api-tutorials',commit=commit,external_strategy_executed=False,backtest_results=0),indent=2)+'\n')
 print('PINNED',commit,[(Path(r['path']).name,r['status']) for r in receipts],flush=True)
if __name__=='__main__':main()
