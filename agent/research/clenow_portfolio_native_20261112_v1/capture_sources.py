"""Pin published complete-strategy rules before new portfolio/account outcomes."""
from pathlib import Path
from datetime import datetime,timezone
import requests,hashlib,json
H=Path(__file__).resolve().parent;out=H/'runtime/reference';out.mkdir(parents=True)
receipts=[]
def capture(url,name):
 r=requests.get(url,timeout=30);p=out/name;p.write_bytes(r.content);receipts.append(dict(url=url,status=r.status_code,path=str(p),sha256=hashlib.sha256(r.content).hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat()));(H/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');return r
repo='fbertram/TuringTrader';path='BooksAndPubsV2/Clenow_StocksOnTheMove_v2.cs'
a=capture('https://api.github.com/repos/'+repo+'/commits?path='+path+'&per_page=1','turing_commits.json').json();commit=a[0]['sha']
for part,name in [(path,'Clenow_StocksOnTheMove_v2.cs'),('LICENSE','TuringTrader_LICENSE')]:capture('https://raw.githubusercontent.com/'+repo+'/'+commit+'/'+part,name)
capture('https://www.turingtrader.com/portfolios/clenow-stocks-on-the-move/','published_rules.html')
capture('https://cmtassociation.org/podcast/fill-the-gap-episode-seven-with-special-guest-andreas-clenow/','author_CMT_interview.html')
repo2='frederickpek/clenow';a=capture('https://api.github.com/repos/'+repo2+'/commits?per_page=1','secondary_commits.json').json();commit2=a[0]['sha'];capture('https://raw.githubusercontent.com/'+repo2+'/'+commit2+'/README.md','secondary_README.md')
(H/'source_versions.json').write_text(json.dumps(dict(primary_repo=repo,primary_commit=commit,secondary_repo=repo2,secondary_commit=commit2,new_returns_computed=False,reference_engines_executed=False),indent=2)+'\n');print('PINNED',commit,commit2,flush=True)
