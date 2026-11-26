"""Pin two untested repository signals;do not execute downloaded source."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil
from backtest.loaders._http import throttled_get

HERE=Path(__file__).resolve().parent
OLD=HERE.with_name('operating_indicators_source_native_20261114_v1')
COMMIT='9f053398c4995651d822e90d81526d0644c6f3e5'
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'source_receipts.json').exists()
 references=HERE/'references';references.mkdir(exist_ok=False)
 old_receipts={Path(r['path']).name:r for r in read(OLD/'source_receipts.json')}
 for name in ['github_tree.json','SignalDoc.csv','LICENSE']:
  record=old_receipts[name];assert record['status']==200 and sha(record['path'])==record['sha256']
 tree=read(OLD/'references/github_tree.json');assert not tree.get('truncated')
 paths=[f'Signals/{kind}/Predictors/{signal}.{suffix}'for signal in ['NumEarnIncrease','DebtIssuance']for kind,suffix in [('pyCode','py'),('LegacyStataCode','do')]]
 blobs={r['path']:r['sha']for r in tree['tree']};assert all(p in blobs for p in paths)
 save('source_capture_protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
   repository='OpenSourceAP/CrossSection',commit=COMMIT,paths=paths,
   existing_reference_reuses=['github_tree.json','SignalDoc.csv','LICENSE'],
   new_HTTP_maximum=4,automatic_retries=0,downloaded_code_executed=False,
   new_financial_or_market_requests=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 receipts=[]
 for name in ['github_tree.json','SignalDoc.csv','LICENSE']:
  old=old_receipts[name];target=references/name;shutil.copyfile(old['path'],target)
  receipts.append(dict(url=old['url'],path=str(target),status=200,new_HTTP=False,
                       reused_receipt=str(OLD/'source_receipts.json'),sha256=sha(target)))
 for path in paths:
  url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{path}'
  response=throttled_get(url,host_key='github',min_interval=1.,timeout=30.)
  target=references/Path(path).name;target.write_bytes(response.content)
  record=dict(url=url,returned_url=response.url,path=str(target),status=response.status_code,
              new_HTTP=True,sha256=sha(target),captured_at=datetime.now(timezone.utc).isoformat())
  receipts.append(record);save('source_receipts.json',receipts)
  assert response.status_code==200 and response.url==url
  body=response.content;gitblob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
  assert gitblob==blobs[path],path
  record['git_blob_sha1']=gitblob;save('source_receipts.json',receipts)
 print('PINNED2 source signals;4HTTP200;3cached references reused;0source execution')
if __name__=='__main__':main()
