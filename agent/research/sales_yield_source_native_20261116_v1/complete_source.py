"""Complete native source reads from captured bytes;no further requests."""
import os,json
from common import HERE,read,save,sha

def main():
 assert not(HERE/'source_admission.json').exists()
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 documents=[]
 for name in ['SP.py','SP.do','SP_SignalDoc.txt','LICENSE']:
  source=HERE/'references'/name;target=source.with_name(name+'.txt');target.write_bytes(source.read_bytes())
  r=json.loads(DocReaderTool().execute(file_path=str(target)));save(HERE/('read_'+name.replace('.','_')+'.json'),r)
  assert r['status']=='ok'and not r['truncated'];documents.append(r)
 save(HERE/'native_document_readback.json',documents)
 save(HERE/'source_admission.json',dict(source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',formula='annual sales / market equity',direction=1,source='OpenSourceAP SP/BarbeeMukherjiRaines1996Table2Model1',source_class='Predictor',source_code_imported_or_executed=False,full_original_paper_read=False,new_http200=2,reused_references=3,all_git_blob_sha_matches=True,native_DocReader_calls=4,earlier_unpersisted_reader_attempt='Original source reader exited1 at a non-ok/truncated result;initial traceback and code preserved;now read exact-byte text copies without new downloads',existing_fund_ps_ttm='CN data namespace/negative zscored PS;related valuation mechanism,not same declared data contract',other_inspected_sources_not_selected={'BetaTailRisk':'120month/min72 history cannot support entire42decision cache window','ChAssetTurnover':'NOA components are not total Assets;do not substitute','CBOperProf':'ceq and exact working-capital field/filter gaps;do not zero-fill absent SEC tags','MeanRankRevGrowth':'six-year calendar support unavailable at earliest decisions'}))
 print('COMPLETE_SP_DOCREAD',len(documents),flush=True)
if __name__=='__main__':main()
