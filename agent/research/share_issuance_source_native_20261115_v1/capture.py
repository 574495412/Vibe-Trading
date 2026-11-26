"""Pin original signal kernels; source reading only, no code execution."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from backtest.loaders._http import throttled_get

HERE = Path(__file__).resolve().parent
COMMIT = '9f053398c4995651d822e90d81526d0644c6f3e5'


def main():
    previous = HERE.parent / 'operating_indicators_source_native_20261114_v1/references'
    tree = json.loads((previous / 'github_tree.json').read_text())
    blobs = {r['path']: r['sha'] for r in tree['tree']}
    receipts = []
    for name in ['ShareIss1Y.py', 'NetEquityFinance.py', 'ShareRepurchase.py']:
        source = 'Signals/pyCode/Predictors/' + name
        url = f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{source}'
        response = throttled_get(url, host_key='github_raw', min_interval=1., timeout=30)
        body = response.content; path = HERE / 'references' / name; path.write_bytes(body)
        row = dict(url=url, status=response.status_code, path=str(path), bytes=len(body),
                   sha256=hashlib.sha256(body).hexdigest(), git_blob=blobs[source])
        receipts.append(row); (HERE / 'source_receipts.json').write_text(json.dumps(receipts, indent=2)+'\n')
        assert response.status_code == 200
        assert hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest() == blobs[source]
    for name in ['github_tree.json', 'SignalDoc.csv', 'LICENSE']:
        path = previous / name
        if path.is_file():
            (HERE / 'references' / name).write_bytes(path.read_bytes())
    print('PINNED3SOURCE_KERNELS',datetime.now(timezone.utc).isoformat(),flush=True)


if __name__=='__main__':
    main()
