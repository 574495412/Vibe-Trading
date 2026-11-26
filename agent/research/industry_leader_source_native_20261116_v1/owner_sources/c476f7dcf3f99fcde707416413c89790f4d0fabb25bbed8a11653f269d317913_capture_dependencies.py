"""Pin source rank/industry definitions before choosing native adaptations."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,urllib.request
from capture_source import HERE,COMMIT

def main():
    assert not(HERE/'source_dependencies.json').exists()
    tree=json.loads((HERE.parent/'sales_inventory_growth_native_20261115_v1/references/github_tree.json').read_text())
    entries={r['path']:r for r in tree['tree']};receipts=[]
    for path in ['Signals/pyCode/utils/sicff.py','Signals/pyCode/utils/stata_replication.py','LICENSE']:
        url='https://raw.githubusercontent.com/OpenSourceAP/CrossSection/'+COMMIT+'/'+path
        row=dict(url=url,commit=COMMIT,source_path=path,captured_at=datetime.now(timezone.utc).isoformat(),retries=0)
        try:
            with urllib.request.urlopen(url,timeout=40)as response:body=response.read();row['status']=response.status
        except Exception as error:
            row['error']=repr(error);receipts.append(row);(HERE/'source_dependencies.json').write_text(json.dumps(receipts,indent=2)+'\n');raise
        blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
        assert blob==entries[path]['sha']and row['status']==200
        target=HERE/'references'/Path(path).name;target.write_bytes(body)
        row.update(path=str(target),sha256=hashlib.sha256(body).hexdigest(),git_blob_sha1=blob,bytes=len(body));receipts.append(row)
    (HERE/'source_dependencies.json').write_text(json.dumps(receipts,indent=2)+'\n')
    print('DEPENDENCIES_CAPTURED',len(receipts),flush=True)

if __name__=='__main__':main()
