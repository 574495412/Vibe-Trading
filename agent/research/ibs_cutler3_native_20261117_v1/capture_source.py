"""Primary source ingestion; strategy math is independently implemented."""
from datetime import datetime,timezone
import json,os,urllib.request
from common import HERE,read,save,sha
def main():
 p=read(HERE/'protocol.json');out=HERE/'references/pagonidis_ibs.pdf';assert not out.exists()
 request=urllib.request.Request(p['source_paper'],headers={'User-Agent':'Mozilla/5.0 quantitative research source audit'})
 start=datetime.now(timezone.utc).isoformat()
 with urllib.request.urlopen(request,timeout=45) as r:
  body=r.read(8*1024**2+1);status=r.status;headers=dict(r.headers)
 assert status==200 and len(body)<=8*1024**2 and body.startswith(b'%PDF')
 out.write_bytes(body);assert sha(out)==p['expected_paper_sha256']
 save(HERE/'source_receipt.json',dict(url=p['source_paper'],path=str(out),status=status,bytes=len(body),sha256=sha(out),requested_at=start,headers={k:v for k,v in headers.items() if k.lower() in ['last-modified','content-type','etag']},historical_firstseen_certified=False))
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 receipts=[]
 for page in range(1,28):
  result=json.loads(DocReaderTool().execute(file_path=str(out),pages=str(page)))
  assert result['status']=='ok' and not result['truncated']
  receipts.append(dict(pdf_page=page,result=result))
 save(HERE/'native_document_readback.json',receipts)
 print('PINNED_PRIMARY_IBS_SOURCE',status,len(body),len(receipts),sha(out),flush=True)
if __name__=='__main__':main()
