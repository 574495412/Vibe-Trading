"""Capture author-hosted papers and read through the owning document tool."""
import hashlib,json,os,sys
from datetime import datetime,timezone
from pathlib import Path
import requests
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
sys.path.insert(0,str(ROOT/'agent'))
from src.tools.doc_reader_tool import DocReaderTool
sources=[('max','https://pages.stern.nyu.edu/~rwhitela/papers/max%20jfe11.pdf'),('frog','https://academicweb.nd.edu/~zda/Frog.pdf')]
receipts=[]
for name,url in sources:
    response=requests.get(url,timeout=60);response.raise_for_status();assert response.content.startswith(b'%PDF')
    path=HERE/'sources'/f'{name}.pdf';path.write_bytes(response.content)
    result=json.loads(DocReaderTool().execute(file_path=str(path)))
    (HERE/'sources'/f'{name}_read_document.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    assert result['status']=='ok',result
    (HERE/'sources'/f'{name}.txt').write_text(result['text'])
    receipts.append({'id':name,'url':url,'final_url':response.url,'path':str(path),'sha256':hashlib.sha256(response.content).hexdigest(),'captured_at_utc':datetime.now(timezone.utc).isoformat(),'read_document':{k:v for k,v in result.items() if k!='text'}})
    print(name,{k:v for k,v in result.items() if k not in ['text','file']})
(HERE/'source_manifest.json').write_text(json.dumps(receipts,indent=2,ensure_ascii=False)+'\n')
