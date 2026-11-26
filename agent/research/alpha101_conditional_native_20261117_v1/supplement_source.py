"""Read the exact formula/helper pages missing from the first source selection."""
import os,json
from common import HERE,ROOT,read,save
os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(ROOT)
from src.config.accessor import reset_env_config
reset_env_config()
from src.tools.doc_reader_tool import DocReaderTool
prior=read(HERE/'native_doc_readback.json');save(HERE/'native_doc_readback_first_selection.json',prior)
for page in [8,11,14]:
 kwargs=dict(file_path=str(HERE/'references/101_formulaic_alphas_v3.pdf'),pages=str(page))
 result=json.loads(DocReaderTool().execute(**kwargs));assert result['status']=='ok'and not result['truncated']
 prior.append(dict(arguments=kwargs,result=result))
save(HERE/'native_doc_readback.json',prior)
r=read(HERE/'source_reuse.json');r['native_doc_reads']=len(prior);r['paper_pages']=[1,8,9,10,11,14];r['initial_page_selection_incomplete_preserved']=True;save(HERE/'source_reuse.json',r)
print('SOURCE_SUPPLEMENT',len(prior),flush=True)
