"""Pinned primary Size/Price code capture and complete native text reads."""
import urllib.request,hashlib,json,os
from datetime import datetime,timezone
from common import HERE,read,save,sha
COMMIT='9f053398c4995651d822e90d81526d0644c6f3e5'
def main():
 assert not(HERE/'source_receipts.json').exists()
 old=HERE.parent/'sales_yield_source_native_20261116_v1/references';tree=read(old/'github_tree.json');assert not tree.get('truncated')
 blobs={r['path']:r['sha']for r in tree['tree']}
 wanted=[f'Signals/{folder}/Predictors/{name}.{ext}'for name in ['Size','Price']for folder,ext in [('pyCode','py'),('LegacyStataCode','do')]]
 assert all(path in blobs for path in wanted)
 save(HERE/'source_capture_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),commit=COMMIT,wanted=wanted,before_new_features=True,imports_or_execution_of_reference_code=False))
 out=HERE/'references';out.mkdir();receipts=[]
 for path in wanted:
  url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{path}';target=out/path.split('/')[-1]
  try:
   with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
   target.write_bytes(body);blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest();assert blob==blobs[path]
   receipts.append(dict(url=url,path=str(target),status=status,sha256=sha(target),bytes=len(body),git_blob_sha=blob,expected_git_blob_sha=blobs[path],retries=0,captured_at=datetime.now(timezone.utc).isoformat()))
  except Exception as exc:
   receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',receipts);raise
  save(HERE/'source_receipts.json',receipts)
 for name in ['SignalDoc.csv','LICENSE','github_tree.json']:
  target=out/name;target.write_bytes((old/name).read_bytes());receipts.append(dict(path=str(target),sha256=sha(target),reused_from=str(old/name),new_http=False));save(HERE/'source_receipts.json',receipts)
 import pandas as pd
 doc=pd.read_csv(out/'SignalDoc.csv')
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 texts=[]
 for n in ['Size','Price']:
  row=doc.loc[doc.Acronym.eq(n)];assert len(row)==1 and row.iloc[0]['Sign']==-1
  texts.extend([(n+'.py',(out/(n+'.py')).read_text()),(n+'.do',(out/(n+'.do')).read_text()),(n+'_metadata',row.to_csv(index=False))])
 texts.append(('LICENSE',(out/'LICENSE').read_text()));docs=[]
 for name,body in texts:
  for pos in range(0,len(body),12000):
   target=out/f'{name}_part{pos//12000}.txt';target.write_text(body[pos:pos+12000]);r=json.loads(DocReaderTool().execute(file_path=str(target)))
   assert r['status']=='ok'and not r['truncated']and r['text']==target.read_text();docs.append(r)
 save(HERE/'native_document_readback.json',docs)
 save(HERE/'source_admission.json',dict(commit=COMMIT,license='GPL2/read-only reference;independent formula implementation',new_HTTP200=4,reused_references=3,complete_native_DocReader_receipts=len(docs),full_original_papers_read=False,
 source_filters='Python reads monthlyCRSP directly;shrcd in10/11/12 and exchcd1/2/3;current fixed2022US495 cannot certify CRSP codes',
 source_directions={'Size':-1,'Price':-1},source_formulas={'Size':'-log(mve_c)','Price':'-log(abs(prc))'},
 source_periods={'Size':'SignalDoc June12month portfolios','Price':'SignalDoc December1month;regression evidence'},
 prior_similarity='academic_smb is a dollar-volume proxy,not reported market equity;fund_ps_ttm/sales proxy are valuation ratios,not nominal price'))
 print('CAPTURED_SIZE_PRICE',len(receipts),len(docs),flush=True)
if __name__=='__main__':main()
