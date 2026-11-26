"""Reuse exact primary sources; native full-text reads, no third-party execution."""
import os,shutil
from datetime import datetime,timezone
from common import HERE,ROOT,read,save,sha

def main():
 old=read(HERE.parent/'alpha101_conditional_native_20261117_v1/protocol.json');source=old['github_source'];assert sha(source['path'])==source['sha256']
 pdf=HERE.parent/'alpha101_bounded_native_20261116_v1/references/101_formulaic_alphas_v3.pdf';assert sha(pdf)=='1f9c21afe32dcb3ee77b31548acdaea00451fbfa1c0ee10c907867bcc736fce9'
 shutil.copyfile(pdf,HERE/'references/101_formulaic_alphas_v3.pdf')
 needles=['def alpha007(','def alpha008(','def alpha017(','def alpha021(','def alpha043(','def alpha101(','def ts_rank(','def ts_sum(','def ts_mean(','def rank(','def ts_std(']
 cells=[dict(cell=i,source=''.join(c.get('source',[])))for i,c in enumerate(read(source['path'])['cells'])if any(k in ''.join(c.get('source',[]))for k in needles)]
 assert all(any(k in c['source']for c in cells)for k in needles)
 save(HERE/'references/fixed_github_cells.json',cells)
 (HERE/'references/fixed_github_definitions.txt').write_text('\n\n'.join('CELL '+str(c['cell'])+'\n'+c['source']for c in cells))
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(ROOT)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 import json
 docs=[]
 for path,pages in[(HERE/'references/101_formulaic_alphas_v3.pdf',str(n))for n in[4,8,9,10,15]]+[(HERE/'references/fixed_github_definitions.txt','')]:
  kwargs=dict(file_path=str(path),pages=pages);r=json.loads(DocReaderTool().execute(**kwargs));docs.append(dict(arguments=kwargs,result=r));save(HERE/'native_doc_readback.json',docs)
  assert r['status']=='ok'and not r['truncated']
 save(HERE/'source_reuse.json',dict(at=datetime.now(timezone.utc).isoformat(),github_source=source,paper_path=str(HERE/'references/101_formulaic_alphas_v3.pdf'),paper_sha256=sha(pdf),paper_pages=[4,8,9,10,15],native_doc_reads=len(docs),source_cells=len(cells),new_direct_source_HTTP=0,web_primary_paper_lookups=1,notebook_executed=False,new_market_SEC_news_action_requests=0))
 save(HERE/'source_formula_admission.json',dict(primary='Paper1601.00991v3/existingnativeRegistrywith documentednativehelpers',factors=['alpha101_'+n for n in['007','008','017','021','043','101']],paper_source_signs=[1]*6,
  formulas={'alpha101_007':'adv20<volume?(-ts_rank(abs(delta(close,7)),60)*sign(delta(close,7))):-1','alpha101_008':'-rank(sum(open,5)*sum(returns,5)-delay(sum(open,5)*sum(returns,5),10))','alpha101_017':'-rank(ts_rank(close,10))*rank(delta(delta(close,1),1))*rank(ts_rank(volume/adv20,5))','alpha101_021':'mean8+sd8<mean2?-1:(mean2<mean8-sd8?1:(volume/adv20>=1?1:-1))','alpha101_043':'ts_rank(volume/adv20,20)*ts_rank(-delta(close,7),8)','alpha101_101':'(close-open)/(high-low+.001)'},
  native_support={'alpha101_007':{'close':67,'volume':20},'alpha101_008':{'close':16,'open':15},'alpha101_017':{'close':10,'volume':24},'alpha101_021':{'close':8,'volume':20},'alpha101_043':{'close':15,'volume':39},'alpha101_101':{'open':1,'high':1,'low':1,'close':1}},
  github_conflicts={'021':'Actualcond2 usesmean8+sd8>mean2,insteadofpaper mean2<mean8-sd8;followpaper/native','043':'Actualsignature has no v parameter though v referenced;no execution;followpaper/native','007':'NativeChinesecomment mentionsVWAP/-volume,actualnative/paper usesnoVWAP andconstant-1;actualcode governs','ts_rank':'Textbookhelper usesraw ranks1..n,nativepercentile0..1;007constantfallback changes relativecrosssectionordering,localadapter explicitlyretained,nottextbookexactreplication'},
  native_conventions='Averagepercentilerank/time-seriesrank,sampleSD,signed1e-12safe_div andexactzeroUNKNOWN;007complete67closes evenifelseconstant;008needs16close/15open versusmetadata15;017volume24 versusadvisorymetadata25;101sourcedelay1momentum despitelegacyreversaltheme',
  source_horizon='All six have source delay1;5sessionlocaldiagnostic usescompletedclose+5min thenconditionalnextopen,not source-specific optimum or fundedpaperreplication',new_outcomes_observed=False))
 print('SOURCES_READ',len(docs),len(cells),flush=True)

if __name__=='__main__':main()
