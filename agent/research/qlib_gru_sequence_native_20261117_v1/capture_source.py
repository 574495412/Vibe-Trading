"""Pinned public source + native document ingestion; no stock fit or returns."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, urllib.request

HERE = Path(__file__).resolve().parent
COMMIT = '54355232463878d2eebb91fe0ee5fa7fa1f5976c'
FILES = {
    'workflow.yaml': 'examples/benchmarks/GRU/workflow_config_gru_Alpha158.yaml',
    'pytorch_gru_ts.py': 'qlib/contrib/model/pytorch_gru_ts.py',
    'dataset.py': 'qlib/data/dataset/__init__.py',
    'processor.py': 'qlib/data/dataset/processor.py',
    'handler.py': 'qlib/contrib/data/handler.py',
    'LICENSE.txt': 'LICENSE',
}

def main():
    from src.tools.doc_reader_tool import DocReaderTool
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    receipts = []
    for name, remote in FILES.items():
        url = f'https://raw.githubusercontent.com/microsoft/qlib/{COMMIT}/{remote}'
        path = HERE/'references'/name
        assert not path.exists()
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read(); status = response.status
        assert status == 200
        path.write_bytes(body)
        parts = []
        text = body.decode('utf-8')
        for number, start in enumerate(range(0, len(text), 12000)):
            part = HERE/'references'/f'{name}.part{number}.txt'
            part.write_text(text[start:start+12000])
            result = json.loads(DocReaderTool().execute(file_path=str(part)))
            assert result['status'] == 'ok' and not result['truncated']
            out = part.with_suffix('.reader.json'); out.write_text(json.dumps(result, indent=2))
            parts.append(dict(path=str(part), result=str(out), chars=result['char_count']))
        receipts.append(dict(url=url, path=str(path), status=status, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), parts=parts))
    (HERE/'source_receipts.json').write_text(json.dumps(dict(captured_at=datetime.now(timezone.utc).isoformat(), commit=COMMIT, receipts=receipts), indent=2)+'\n')
    print('PINNED_SOURCES',len(receipts),'NATIVE_DOCUMENT_READS',sum(len(r['parts']) for r in receipts))

if __name__ == '__main__':main()
