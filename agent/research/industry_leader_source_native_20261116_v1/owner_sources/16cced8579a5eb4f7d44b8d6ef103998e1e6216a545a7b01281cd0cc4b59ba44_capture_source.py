"""Capture known immutable public source files; no denied API or quote requests."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
COMMIT = '9f053398c4995651d822e90d81526d0644c6f3e5'


def main():
    folder = HERE/'references'; folder.mkdir(exist_ok=False)
    tree_path = HERE.parent/'sales_inventory_growth_native_20261115_v1/references/github_tree.json'
    tree = json.loads(tree_path.read_text())
    entries = {r['path']:r for r in tree['tree']}
    receipts = []
    for language,base,extension in [('python','Signals/pyCode/Predictors/','py'),
                                     ('stata','Signals/LegacyStataCode/Predictors/','do')]:
        for name in ['IndRetBig','EarnSupBig']:
            source = base+name+'.'+extension
            url = 'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/'+COMMIT+'/'+source
            record = dict(url=url,commit=COMMIT,source_path=source,language=language,
                          captured_at=datetime.now(timezone.utc).isoformat(),retries=0)
            try:
                with urllib.request.urlopen(url,timeout=40) as response:
                    body = response.read(); record['status'] = response.status
            except Exception as error:
                record['error'] = repr(error); receipts.append(record)
                (HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
                raise
            target = folder/(name+'.'+extension); target.write_bytes(body)
            blob = hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
            assert blob == entries[source]['sha'] and record['status']==200
            record.update(path=str(target),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),git_blob_sha1=blob)
            receipts.append(record)
    (HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
    print('SOURCE_CAPTURED',len(receipts),'blob-matched files',flush=True)


if __name__ == '__main__':
    main()
