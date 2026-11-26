"""Capture pinned OLMAR source;never execute an upstream account engine."""
from datetime import datetime,timezone
import urllib.request,os,json,ast
from common import HERE,read,save,sha
COMMIT='00af0d4ce30c184a212203c3dcb2cb76a820f925'
def main():
 assert not(HERE/'source_receipts.json').exists()
 wanted=['universal/algos/olmar.py','universal/tools.py','universal/algo.py','LICENSE','README.md','pyproject.toml']
 save(HERE/'source_capture_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),repository='Marigold/universal-portfolios',HEAD_ls_remote=COMMIT,wanted=wanted,source_code_not_imported=True,before_new_scores_or_accounts=True))
 out=HERE/'references';out.mkdir();rows=[]
 for path in wanted:
  url=f'https://raw.githubusercontent.com/Marigold/universal-portfolios/{COMMIT}/{path}';target=out/path.split('/')[-1]
  try:
   with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
   target.write_bytes(body);rows.append(dict(url=url,path=str(target),sha256=sha(target),status=status,bytes=len(body),retries=0,captured_at=datetime.now(timezone.utc).isoformat()))
  except Exception as exc:
   rows.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',rows);raise
  save(HERE/'source_receipts.json',rows)
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 docs=[]
 # Full OLMAR plus the actual simplex and source weight-carry/clock owner methods.
 texts=[('olmar_full',(out/'olmar.py').read_text()),('LICENSE',(out/'LICENSE').read_text()),('pyproject',(out/'pyproject.toml').read_text()),('README',(out/'README.md').read_text())]
 wants={'tools.py':{'simplex_proj'},'algo.py':{'weights','run','_convert_prices','init_weights','init_step'}}
 for filename,names in wants.items():
  source=(out/filename).read_text()
  for node in ast.walk(ast.parse(source)):
   if isinstance(node,ast.FunctionDef)and node.name in names:texts.append((filename+'_'+node.name,ast.get_source_segment(source,node)))
 for name,body in texts:
  for i in range(0,len(body),12000):
   target=out/(name+'_'+str(i//12000)+'.txt');target.write_text(body[i:i+12000])
   r=json.loads(DocReaderTool().execute(file_path=str(target)));assert r['status']=='ok'and not r['truncated'];docs.append(r)
 save(HERE/'native_document_readback.json',docs)
 print('CAPTURED_OLMAR',len(rows),'nativeDocReads',len(docs),flush=True)
if __name__=='__main__':main()
