"""Pin and read ChEQ and its exact calendar-lag support;never run source code."""
from datetime import datetime,timezone
import hashlib,urllib.request,os,json,ast
import pandas as pd
from common import HERE,read,save,sha
COMMIT='9f053398c4995651d822e90d81526d0644c6f3e5'
def blob(body):return hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
def main():
 assert not(HERE/'source_receipts.json').exists()
 old=HERE.parent/'size_price_source_native_20261116_v1/references';tree=read(old/'github_tree.json');assert not tree.get('truncated');known={r['path']:r['sha']for r in tree['tree']}
 save(HERE/'source_capture_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),commit=COMMIT,before_new_history_scores_or_outcomes=True,new_file='Signals/LegacyStataCode/Predictors/ChEQ.do',others='Reused pinned bytes with Gitblob verification'))
 out=HERE/'references';out.mkdir();receipts=[]
 for source,relative in [(HERE.parent/'market_leverage_source_native_20261114_v1/references/ChEQ.py','Signals/pyCode/Predictors/ChEQ.py'),(HERE.parent/'offseason_reversal_source_native_20261113_v1/references/stata_replication.py','Signals/pyCode/utils/stata_replication.py')]:
  body=source.read_bytes();assert blob(body)==known[relative]
  target=out/source.name;target.write_bytes(body);receipts.append(dict(path=str(target),sha256=sha(target),reused_from=str(source),expected_git_blob_sha=known[relative],git_blob_sha=blob(body),new_HTTP=False))
 relative='Signals/LegacyStataCode/Predictors/ChEQ.do';url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{relative}';target=out/'ChEQ.do'
 try:
  with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
  assert blob(body)==known[relative];target.write_bytes(body);receipts.append(dict(url=url,path=str(target),status=status,sha256=sha(target),git_blob_sha=blob(body),expected_git_blob_sha=known[relative],retries=0,captured_at=datetime.now(timezone.utc).isoformat()))
 except Exception as exc:
  receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',receipts);raise
 for name in ['SignalDoc.csv','LICENSE','github_tree.json']:
  target=out/name;target.write_bytes((old/name).read_bytes());receipts.append(dict(path=str(target),sha256=sha(target),reused_from=str(old/name),new_HTTP=False))
 save(HERE/'source_receipts.json',receipts)
 doc=pd.read_csv(out/'SignalDoc.csv');row=doc.loc[doc.Acronym.eq('ChEQ')];assert len(row)==1 and row.iloc[0]['Sign']==-1 and row.iloc[0]['Cat.Signal']=='Predictor'
 texts=[('ChEQ.py',(out/'ChEQ.py').read_text()),('ChEQ.do',(out/'ChEQ.do').read_text()),('SignalDoc_ChEQ',row.to_csv(index=False)),('LICENSE',(out/'LICENSE').read_text())]
 source=(out/'stata_replication.py').read_text()
 for node in ast.walk(ast.parse(source)):
  if isinstance(node,ast.FunctionDef)and node.name in {'stata_multi_lag','fill_date_gaps'}:texts.append((node.name,ast.get_source_segment(source,node)))
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 docs=[]
 for name,text in texts:
  for i in range(0,len(text),12000):
   target=out/f'{name}_{i//12000}.txt';target.write_text(text[i:i+12000]);r=json.loads(DocReaderTool().execute(file_path=str(target)))
   assert r['status']=='ok'and not r['truncated'];docs.append(r)
 save(HERE/'native_source_readback.json',docs)
 save(HERE/'source_admission.json',dict(commit=COMMIT,new_HTTP200=1,reused_sources=5,full_paper_read=False,source='LockwoodPrombutr2010Table4ASUSG via pinnedChEQ code',formula='negative current common equity / exact12calendar-month prior common equity;both strictly positive;no minus1',source_period='June12month/sourcemetadata252;local monthly labels/holdings distinct',source_direction=-1,license='GPL2 read-only reference;independent formula',native_DocReader_calls=len(docs),source_code_imported_or_executed=False))
 print('CAPTURED_CHEQ',len(receipts),len(docs),flush=True)
if __name__=='__main__':main()
