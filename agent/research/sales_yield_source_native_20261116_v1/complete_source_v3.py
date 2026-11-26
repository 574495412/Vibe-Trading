"""Complete captured source/license reads;preserve earlier reader failures."""
import json,os
from common import HERE,read,save

def main():
 assert not(HERE/'source_admission.json').exists()
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 source=(HERE/'references/LICENSE').read_text();names=['SP.py.txt','SP.do.txt','SP_SignalDoc.txt.txt']
 pieces=[source[i:i+9000]for i in range(0,len(source),9000)]
 assert ''.join(pieces)==source
 for i,body in enumerate(pieces):
  name=f'LICENSE_chunk{i}.txt';(HERE/'references'/name).write_text(body);names.append(name)
 documents=[]
 for name in names:
  p=HERE/'references'/name;r=json.loads(DocReaderTool().execute(file_path=str(p)))
  assert r['status']=='ok'and not r['truncated']and r['text']==p.read_text();documents.append(r)
 save(HERE/'native_document_readback.json',documents)
 save(HERE/'source_admission.json',dict(source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',formula='annual sales / market equity',direction=1,source='OpenSourceAP SP/BarbeeMukherjiRaines1996Table2Model1',source_class='Predictor',source_code_imported_or_executed=False,full_original_paper_read=False,new_http200=2,reused_references=3,all_git_blob_sha_matches=True,complete_native_DocReader_receipts=len(documents),GPL_full_text_chunks=len(pieces),GPL_full_chars=len(source),preserved_reader_failures=['Original and complete_source.py assert on GPL license15000char truncation;tracebacks and truncated receipt retained','Auxiliary validation incorrectly assumed two9000char chunks for18092chars;correct3chunks','Auxiliary validation incorrectly expected outer-whitespace stripping;native reader preserves exacttext;fixed checks'],existing_fund_ps_ttm='Related CN valuation with negative-zscored PS;not independent new mechanism',other_inspected_sources_not_selected={'BetaTailRisk':'120month/min72 cannot support original full42decision window','ChAssetTurnover':'Source NOA components are not total Assets','CBOperProf':'Original ceq/filter and working-capital field gaps','MeanRankRevGrowth':'Full six-year calendar history missing at earliest decisions'}))
 print('SOURCE_COMPLETE',len(documents),'GPL',len(source),len(pieces),flush=True)
if __name__=='__main__':main()
