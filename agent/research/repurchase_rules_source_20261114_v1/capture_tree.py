from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent
REPO='QuantConnect/Documentation'
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'protocol.json').exists();out=HERE/'references';out.mkdir(exist_ok=False)
 save('protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),stage='Source-rulediscoveryonly;browseralreadyreadQC3calendar-dayandweeklyamountweightedexamples;nofeatureorreturnschosen',repository=REPO,source_purpose='Pin exact primary examples and license before native signal design;SECmanualsourceisnotSmartInsiderfeedreplication',native_owner='factorRegistry/factor_analysisthenSignalEngine/hypothesis/config/backtest/actualbench;notexecutedhere',all286review_study='../repurchase_news_2026_native_20261114_v1',new_factors=0,new_accounts=0,new_benches=0,goal_complete=False))
 receipts=[]
 def get(url,name,limit=16*1024**2):
  r=throttled_get(url,host_key='repurchase_rules_source',min_interval=1.,timeout=30,stream=True);chunks=[];size=0
  for chunk in r.iter_content(65536):
   size+=len(chunk);assert size<=limit;chunks.append(chunk)
  body=b''.join(chunks);p=out/name;p.write_bytes(body);receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(p),bytes=size,sha256=hashlib.sha256(body).hexdigest(),captured_at=datetime.now(timezone.utc).isoformat()));save('reference_receipts.json',receipts);assert r.status_code==200;return body
 repo=json.loads(get('https://api.github.com/repos/'+REPO,'repository.json'));commit=json.loads(get('https://api.github.com/repos/'+REPO+'/commits/'+repo['default_branch'],'commit.json'))['sha'];tree=json.loads(get('https://api.github.com/repos/'+REPO+'/git/trees/'+commit+'?recursive=1','tree.json'));assert not tree['truncated']
 chosen=[e['path']for e in tree['tree']if e['type']=='blob'and(any(x in e['path'].lower()for x in ['corporate buybacks','alternative data universes','smart insider'])or Path(e['path']).name.lower()in ['license','license.md','license.txt'])]
 save('source_tree_matches.json',dict(repository=REPO,commit=commit,repository_license=repo.get('license'),paths=chosen,code_executed=False));print('PINNED',commit);print('\n'.join(chosen))
if __name__=='__main__':main()
