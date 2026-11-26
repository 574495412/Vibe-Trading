"""Pin author anomaly-evaluation code; read only, not a local MPE replication."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from backtest.loaders._http import throttled_get
from src.tools.doc_reader_tool import DocReaderTool
HERE=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    out=HERE/'references';out.mkdir(exist_ok=False);receipts=[]
    def get(url,name):
        r=throttled_get(url,host_key='github_policy_reference',min_interval=1.,timeout=30,stream=True)
        blocks=[];size=0
        for chunk in r.iter_content(65536):
            size+=len(chunk)
            if size>2*1024**2:raise ValueError('Source cap exceeded')
            blocks.append(chunk)
        b=b''.join(blocks);p=out/name;p.write_bytes(b)
        receipts.append(dict(url=url,status=r.status_code,path=str(p),bytes=len(b),sha256=sha(b),captured_at=datetime.now(timezone.utc).isoformat()))
        (HERE/'reference_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');assert r.status_code==200
        return b
    commit=json.loads(get('https://api.github.com/repos/velikov-mihail/AssayingAnomalies/commits/main','commit.json'))['sha']
    for n in ['README.md','LICENSE','test_signal.m']:
        get(f'https://raw.githubusercontent.com/velikov-mihail/AssayingAnomalies/{commit}/{n}',n)
    readbacks=[]
    # LICENSE is plaintext but extensionless; exact-byte copy for native reader.
    (out/'LICENSE.txt').write_bytes((out/'LICENSE').read_bytes())
    for n in ['README.md','LICENSE.txt','test_signal.m']:
        result=json.loads(DocReaderTool().execute(file_path=str(out/n)))
        readbacks.append(dict(source=n,result=result));(HERE/'reference_readbacks.json').write_text(json.dumps(readbacks,indent=2)+'\n')
        assert result['status']=='ok' and not result['truncated'],result
    (HERE/'source_pin.json').write_text(json.dumps(dict(repository='velikov-mihail/AssayingAnomalies',commit=commit,
        source_files=['README.md','LICENSE','test_signal.m'],license='MIT',code_executed=False,
        role='Author evaluation protocol and MPE example;existing MPE index is not our ED4 exposure-continuation signal',
        source_replication=False,USMPD_raw_source_pin='../usmpd_source_native_20261114_v1/source_receipts.json'),indent=2)+'\n')
    print('PINNED_REFERENCE',commit)
if __name__=='__main__':main()
