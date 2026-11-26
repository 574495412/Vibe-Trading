from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import quote
import hashlib,json
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'examples_capture.json').exists();pin=read(HERE/'source_tree_matches.json');receipts=read(HERE/'reference_receipts.json');selected=[p for p in pin['paths']if p=='LICENSE'or p.endswith('/98 Example Applications.html')or p=='03 Writing Algorithms/12 Universes/03 Equity/07 Alternative Data Universes/99 Examples.html']
 assert len(selected)==3
 for path in selected:
  url='https://raw.githubusercontent.com/'+pin['repository']+'/'+pin['commit']+'/'+quote(path,safe='/');r=throttled_get(url,host_key='repurchase_rules_source',min_interval=1.,timeout=30,stream=True);chunks=[];size=0
  for chunk in r.iter_content(65536):size+=len(chunk);assert size<=2*1024**2;chunks.append(chunk)
  body=b''.join(chunks);p=HERE/'references'/path.replace('/','__');p.write_bytes(body);receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(p),repository_path=path,bytes=size,sha256=hashlib.sha256(body).hexdigest(),captured_at=datetime.now(timezone.utc).isoformat()));save('reference_receipts.json',receipts);assert r.status_code==200
 save('examples_capture.json',dict(repository=pin['repository'],commit=pin['commit'],files=selected,source_code_executed=False,new_factors=0,new_accounts=0));print('CAPTURED3PINNEDFILES')
 for r in receipts:
  if 'repository_path'in r:print(r['repository_path'],r['bytes'],r['sha256'])
if __name__=='__main__':main()
