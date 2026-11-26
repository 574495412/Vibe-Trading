"""Read cached primary paper and fixed GitHub cells through native DocReader."""
from datetime import datetime,timezone
from pathlib import Path
import json,os,shutil
from common import HERE,ROOT,read,save,sha

def main():
    prior=read(HERE.parent/'alpha101_volume_range_native_20261117_v1/protocol.json');source=prior['github_source'];assert sha(source['path'])==source['sha256']
    pdf=HERE.parent/'alpha101_bounded_native_20261116_v1/references/101_formulaic_alphas_v3.pdf'
    assert sha(pdf)=='1f9c21afe32dcb3ee77b31548acdaea00451fbfa1c0ee10c907867bcc736fce9'
    shutil.copyfile(pdf,HERE/'references/101_formulaic_alphas_v3.pdf')
    notebook=read(source['path']);selected=[]
    needles=['def alpha001(','def alpha009(','def alpha046(','def ts_argmax(','def ts_std(','def rank(','def power(']
    for i,c in enumerate(notebook['cells']):
        text=''.join(c.get('source',[]))
        if any(key in text for key in needles):selected.append(dict(cell=i,source=text))
    assert all(any(key in x['source']for x in selected)for key in needles)
    save(HERE/'references/fixed_github_cells.json',selected)
    text='\n\n'.join('CELL '+str(x['cell'])+'\n'+x['source']for x in selected)
    (HERE/'references/fixed_github_definitions.txt').write_text(text)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(ROOT)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    receipts=[]
    for path,pages in [(HERE/'references/101_formulaic_alphas_v3.pdf',str(i))for i in [1,9,10]]+[(HERE/'references/fixed_github_definitions.txt','')]:
        kwargs=dict(file_path=str(path),pages=pages);result=json.loads(DocReaderTool().execute(**kwargs))
        receipts.append(dict(arguments=kwargs,result=result));save(HERE/'native_doc_readback.json',receipts)
        assert result['status']=='ok'and not result['truncated'],result
    save(HERE/'source_reuse.json',dict(at=datetime.now(timezone.utc).isoformat(),github_source=source,paper_path=str(HERE/'references/101_formulaic_alphas_v3.pdf'),paper_sha256=sha(pdf),new_direct_source_HTTP=0,web_metadata_lookup='https://arxiv.org/abs/1601.00991 verified v3 2016Mar18;no economic source inference from abstract',native_doc_reads=len(receipts),source_cells=len(selected),notebook_executed=False,new_market_SEC_news_action_requests=0))
    save(HERE/'source_formula_admission.json',dict(primary='Paper1601.00991v3/nativeRegistry',factors=['alpha101_001','alpha101_009','alpha101_046'],paper_source_signs=[1,1,1],
      formulas={'alpha101_001':'rank(ts_argmax(SignedPower(returns<0?stddev(returns,20):close,2),5))-.5','alpha101_009':'min(delta(close,1),5)>0?d1:(max(d1,5)<0?d1:-d1)','alpha101_046':'x=(close20-close10)/10-(close10-close)/10;x>.25?-1:(x<0?1:-d1)'},
      github_conflicts={'001':'Actualcode rank*-.5 versus paper rank-.5;inputclose mutated;followpaper/native,no thirdpartyexecution','046':'Actual cond.where(cond>.25,...) retains cond when paper specifies -1 and other branches differ;followpaper/native','argmax_ties':'Packt np.argmax picks earliest tie,native helper most recent;native local convention retained and independently audited','009':'Formula and native agree;source early NaN branch output differs;complete6close guard retained'},
      native_conventions='Averagepercentileranks,sampleSD,mostrecentargmaxtie;001complete25close despite positivebranches potentially needingless;009six,046twentyone;allcurrentOHLCvalid andunitboundary guards inherited',
      source_horizon='Paper aggregate0.6..6.4dayholding is not a guarantee for any ofthese three;5session is an explicitly local primarydiagnostic',new_outcomes_observed=False))
    print('SOURCE_READ',len(receipts),len(selected),flush=True)

if __name__=='__main__':main()
