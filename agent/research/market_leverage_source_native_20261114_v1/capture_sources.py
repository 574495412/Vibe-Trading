"""Capture pinned source rules;execute only the project's native reader."""
from datetime import datetime,timezone
from pathlib import Path
import os,shutil,requests
from common import HERE,ROOT,read,save,sha

def main():
    assert not(HERE/'source_receipts.json').exists()
    refs=HERE/'references';refs.mkdir()
    base='https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/'
    jobs=[('Leverage.py','Signals/pyCode/Predictors/Leverage.py'),('Leverage.do','Signals/LegacyStataCode/Predictors/Leverage.do'),('ChEQ.py','Signals/pyCode/Predictors/ChEQ.py')]
    receipts=[]
    for name,path in jobs:
        url=base+path;r=requests.get(url,timeout=30,stream=True);body=b''
        for part in r.iter_content(65536):
            body+=part
            if len(body)>2*1024**2:raise RuntimeError('Source2MiB bound')
        dest=refs/name;dest.write_bytes(body);receipts.append(dict(url=url,status=r.status_code,path=str(dest),sha256=sha(dest),bytes=len(body),captured_at=datetime.now(timezone.utc).isoformat()))
        save(HERE/'source_receipts.json',receipts);print('SOURCE',name,r.status_code,len(body),flush=True)
    prior=HERE.parent/'cash_productivity_source_native_20261114_v1'
    hashes=read(prior/'evidence_manifest.json')['files'];reused=[]
    for name in ['LICENSE','SignalMasterTable.py']:
        source=prior/'references'/name;assert sha(source)==hashes[str(source)]
        dest=refs/name;shutil.copyfile(source,dest);reused.append(dict(source=str(source),sha256=sha(source),destination=str(dest)))
    save(HERE/'reused_source_receipts.json',reused)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    reader=DocReaderTool();results=[]
    for name in ['Leverage.py','Leverage.do','ChEQ.py','SignalMasterTable.py']:
        result=__import__('json').loads(reader.execute(file_path=str(refs/name)))
        results.append(dict(file=name,result=result));save(HERE/'native_document_receipts.json',results)
        print('INGEST',name,result.get('status'),flush=True)

if __name__=='__main__':main()
