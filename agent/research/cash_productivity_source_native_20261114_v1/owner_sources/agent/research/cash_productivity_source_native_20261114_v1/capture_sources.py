"""Bounded primary-source acquisition and native source ingestion only."""
from datetime import datetime,timezone
import os,shutil
import requests
from common import HERE,ROOT,read,save,sha

COMMIT='9f053398c4995651d822e90d81526d0644c6f3e5'
def main():
    assert not(HERE/'source_receipts.json').exists()
    assert shutil.disk_usage(HERE).free>1024**3
    refs=HERE/'references';refs.mkdir(exist_ok=False)
    base=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/'
    jobs=[('CashProd.py',base+'Signals/pyCode/Predictors/CashProd.py'),('CashProd.do',base+'Signals/LegacyStataCode/Predictors/CashProd.do'),('SignalMasterTable.py',base+'Signals/pyCode/SignalMasterTable.py'),('NOA.py',base+'Signals/pyCode/Predictors/NOA.py'),('ChandrashekarRao2006.pdf','https://efmaefm.org/0efmameetings/EFMA%20ANNUAL%20MEETINGS/2007-Austria/papers/0690.pdf')]
    receipts=[]
    for name,url in jobs:
        r=requests.get(url,timeout=35,stream=True);body=b''
        for part in r.iter_content(65536):
            body+=part
            if len(body)>2*1024**2:raise RuntimeError('Source exceeds2MiB limit')
        path=refs/name;path.write_bytes(body)
        receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(path),sha256=sha(path),bytes=len(body),captured_at=datetime.now(timezone.utc).isoformat()))
        save(HERE/'source_receipts.json',receipts)
        print('SOURCE',name,r.status_code,len(body),flush=True)
    license_source=HERE.parent/'capex_growth_source_native_20261114_v1/references/LICENSE'
    shutil.copyfile(license_source,refs/'LICENSE')
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    reader=DocReaderTool();out=[]
    for receipt in receipts:
        if receipt['status']!=200:continue
        result=__import__('json').loads(reader.execute(file_path=receipt['path']))
        out.append(dict(file=receipt['path'],result=result));save(HERE/'native_document_receipts.json',out)
        print('INGEST',__import__('pathlib').Path(receipt['path']).name,result.get('status'),flush=True)
    save(HERE/'license_reuse_receipt.json',dict(source=str(license_source),sha256=sha(license_source),destination=str(refs/'LICENSE')))

if __name__=='__main__':main()
