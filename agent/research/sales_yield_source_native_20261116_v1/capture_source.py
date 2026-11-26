"""Capture fixed primary code;reuse pinned doc/license/tree without downloads."""
from datetime import datetime,timezone
import hashlib,os,urllib.request
import pandas as pd
from common import HERE,ROOT,read,save,sha
COMMIT='9f053398c4995651d822e90d81526d0644c6f3e5'
def main():
 assert not(HERE/'source_capture_plan.json').exists()
 previous=HERE.parent/'sales_inventory_growth_native_20261115_v1'
 tree_path=HERE.parent/'financial_score_source_native_20261115_v1/references/github_tree.json'
 tree=read(tree_path);assert not tree.get('truncated');files={r['path']:r for r in tree['tree']}
 wanted=['Signals/pyCode/Predictors/SP.py','Signals/LegacyStataCode/Predictors/SP.do']
 assert all(path in files for path in wanted)
 save(HERE/'source_capture_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),commit=COMMIT,wanted=wanted,reuse=['SignalDoc.csv','LICENSE','github_tree.json'],before_features=True))
 out=HERE/'references';out.mkdir();receipts=[]
 for path in wanted:
  url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{path}';target=out/path.split('/')[-1]
  try:
   with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
   target.write_bytes(body);blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest();assert blob==files[path]['sha']
   receipts.append(dict(url=url,path=str(target),status=status,bytes=len(body),sha256=sha(target),git_blob_sha=blob,expected_git_blob_sha=files[path]['sha'],captured_at=datetime.now(timezone.utc).isoformat(),retries=0))
  except Exception as exc:
   receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',receipts);raise
  save(HERE/'source_receipts.json',receipts)
 for name,source in [('SignalDoc.csv',previous/'references/SignalDoc.csv'),('LICENSE',previous/'references/LICENSE'),('github_tree.json',tree_path)]:
  target=out/name;target.write_bytes(source.read_bytes());receipts.append(dict(path=str(target),reused_from=str(source),sha256=sha(target),new_http=False));save(HERE/'source_receipts.json',receipts)
 doc=pd.read_csv(out/'SignalDoc.csv');row=doc.loc[doc.Acronym.eq('SP')].to_dict('records');assert len(row)==1 and row[0]['Sign']==1 and row[0]['Cat.Signal']=='Predictor'
 # CSV contains NaN in unrelated optional metadata;serialize the exact selected row as text.
 (out/'SP_SignalDoc.txt').write_text(doc.loc[doc.Acronym.eq('SP')].to_csv(index=False))
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 documents=[]
 for name in ['SP.py','SP.do','SP_SignalDoc.txt','LICENSE']:
  import json
  r=json.loads(DocReaderTool().execute(file_path=str(out/name)));assert r['status']=='ok'and not r['truncated'];documents.append(r)
 save(HERE/'native_document_readback.json',documents)
 save(HERE/'source_admission.json',dict(source_commit=COMMIT,formula='annual sales / market equity',direction=1,source='OpenSourceAP SP/BarbeeMukherjiRaines1996Table2Model1',source_class='Predictor',source_code_imported_or_executed=False,full_original_paper_read=False,new_http200=2,reused_references=3,all_git_blob_sha_matches=True,native_DocReader_calls=4,existing_fund_ps_ttm='CN data namespace/negative zscored PS;related valuation mechanism,not same declared data contract',other_inspected_sources_not_selected={'BetaTailRisk':'120month/min72 history cannot support entire42decision cache window','ChAssetTurnover':'NOA components are not total Assets;do not substitute','CBOperProf':'ceq and exact working-capital field/filter gaps;do not zero-fill absent SEC tags','MeanRankRevGrowth':'six-year calendar support unavailable at earliest decisions'}))
 print('CAPTURED_SP',len(receipts),'DOCREAD',len(documents),flush=True)
if __name__=='__main__':main()
