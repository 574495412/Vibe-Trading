"""Pin a primary conference paper and read-only GitHub implementation reference."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from backtest.loaders._http import throttled_get
from src.tools.doc_reader_tool import DocReaderTool

HERE = Path(__file__).resolve().parent
REPO = HERE / 'references/github.git'


def main():
    def git(*args):
        return subprocess.check_output(['git', '--git-dir=' + str(REPO), *args], timeout=120)
    commit = git('rev-parse', 'HEAD').decode().strip()
    receipts = []
    for name in ['README.md', 'config.py', 'stop_loss.py', 'stop_loss_monitor.py', 'backtester.py']:
        body = git('show', commit + ':' + name)
        oid = git('rev-parse', commit + ':' + name).decode().strip()
        assert hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        (HERE / 'references' / ('github_' + name)).write_bytes(body)
        receipts.append(dict(source=name, git_blob=oid, sha256=hashlib.sha256(body).hexdigest(), bytes=len(body)))
    (HERE / 'references/github_commit.raw').write_bytes(git('cat-file', 'commit', commit))
    (HERE / 'references/github_root_tree.raw').write_bytes(git('cat-file', 'tree', commit + '^{tree}'))
    url = 'https://www.cicfconf.org/sites/default/files/paper_811.pdf'
    response = throttled_get(url, host_key='cicf', min_interval=1., timeout=30)
    pdf = HERE / 'references/HZZ2014_conference.pdf'
    pdf.write_bytes(response.content)
    receipts.append(dict(url=url, returned_url=response.url, status=response.status_code,
                         bytes=len(response.content), sha256=hashlib.sha256(response.content).hexdigest()))
    assert response.status_code == 200 and response.content.startswith(b'%PDF')
    pages = []
    for page in range(1, 44):
        r = json.loads(DocReaderTool().execute(file_path=str(pdf), pages=str(page)))
        assert r['status'] == 'ok' and not r['truncated'], (page, list(r))
        pages.append(dict(page=page, result=r))
    (HERE / 'references/native_document_pages.json').write_text(json.dumps(pages, ensure_ascii=False, indent=2) + '\n')
    record = dict(captured_at=datetime.now(timezone.utc).isoformat(),
                  primary_paper='HZZ October2014 CICF conference manuscript,43pages;not2016revision',
                  github_repo='https://github.com/Biplab-Ghosh/Momentum_StopLoss',
                  github_commit=commit, github_commit_date=git('show', '-s', '--format=%cI', commit).decode().strip(),
                  github_license='No LICENSE in captured root;reference read only,no code imported/copied/executed',
                  upstream_implementation_is_not_independently_validated=True,
                  receipts=receipts, source_HTTP_GETs=1, public_git_operations_separate=True,
                  SSRN_web_access='403 retained as unadmitted;no retry or access-control bypass',
                  market_or_action_requests=0)
    (HERE / 'source_receipts.json').write_text(json.dumps(record, indent=2) + '\n')
    print('CAPTURED', commit, 'native_document_pages', len(pages), flush=True)


if __name__ == '__main__':
    main()
