"""Acquire primary author rules and ingest through the native DocReader."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil
import requests

HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'source_receipts.json').exists()
    assert shutil.disk_usage(HERE).free>1024**3
    refs=HERE/'references';refs.mkdir()
    urls=[('rules_catalog.html','https://tradingblox.com/originalturtles/originalturtlerules.htm'),('OriginalTurtleRules.pdf','https://tradingblox.com/originalturtles/originalturtlerules.pdf')]
    receipts=[]
    for name,url in urls:
        r=requests.get(url,timeout=45,stream=True);path=refs/name;size=0
        with path.open('wb')as f:
            for chunk in r.iter_content(65536):
                size+=len(chunk)
                if size>24*1024**2:raise RuntimeError('Primary source24MiB bound')
                f.write(chunk)
        receipts.append(dict(url=url,final_url=r.url,status=r.status_code,bytes=size,path=str(path),sha256=sha(path),captured_at=datetime.now(timezone.utc).isoformat()));save('source_receipts.json',receipts)
        print('SOURCE',name,r.status_code,size,flush=True)
    if receipts[-1]['status']!=200:return
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    result=json.loads(DocReaderTool().execute(file_path=str(refs/'OriginalTurtleRules.pdf')))
    save('native_document_receipt.json',result)
    print('INGEST',result.get('status'),list(result)[:8],flush=True)

if __name__=='__main__':main()
