"""Read original ICML source pages after capturing stable paper bytes."""
import urllib.request,os,json
from datetime import datetime,timezone
from pypdf import PdfReader
from common import HERE,read,save,sha
url='https://icml.cc/2012/papers/168.pdf';path=HERE/'references/OLMAR_ICML2012.pdf'
assert not path.exists()
try:
 with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
 path.write_bytes(body);save(HERE/'paper_source_receipt.json',dict(url=url,path=str(path),status=status,bytes=len(body),sha256=sha(path),retries=0,captured_at=datetime.now(timezone.utc).isoformat()))
except Exception as exc:
 save(HERE/'paper_source_receipt.json',dict(url=url,error=repr(exc),retries=0));raise
reader=PdfReader(path);os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
from src.config.accessor import reset_env_config
reset_env_config()
from src.tools.doc_reader_tool import DocReaderTool
rows=[]
for page in range(len(reader.pages)):
 result=json.loads(DocReaderTool().execute(file_path=str(path),pages=str(page+1)))
 assert result['status']=='ok'and not result['truncated'];rows.append(result)
 save(HERE/'paper_native_readback.json',rows)
print('ORIGINAL_PAPER_READ',len(rows),flush=True)
