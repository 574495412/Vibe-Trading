"""Complete missing pinned blobs through ordinary HTTPS after Git TLS failure."""
from datetime import datetime, timezone
import hashlib
import json
import subprocess
from pathlib import Path
from urllib.parse import quote

from backtest.loaders._http import throttled_get
from src.tools.doc_reader_tool import DocReaderTool

HERE = Path(__file__).resolve().parent; REPO = HERE / 'references/github.git'
COMMIT = '93787152b509140e840020a6ccd2cc913d904c2c'


def main():
    def git(*args):
        return subprocess.check_output(['git', '--git-dir=' + str(REPO), *args], timeout=30)
    receipts = []
    for name in ['README.md', 'config.py', 'stop_loss.py', 'stop_loss_monitor.py', 'backtester.py']:
        path = HERE / 'references' / ('github_' + name)
        row = dict(source=name)
        if path.exists():
            body = path.read_bytes(); row['transport'] = 'prior successful Git blob reuse'
        else:
            url = f'https://raw.githubusercontent.com/Biplab-Ghosh/Momentum_StopLoss/{COMMIT}/{quote(name)}'
            response = throttled_get(url, host_key='github_raw', min_interval=1., timeout=30)
            body = response.content; path.write_bytes(body)
            row.update(url=url, status=response.status_code, transport='ordinary verifiedHTTPS,noTLSoverride')
            assert response.status_code == 200
        oid = git('rev-parse', COMMIT + ':' + name).decode().strip()
        assert hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        row.update(git_blob=oid, sha256=hashlib.sha256(body).hexdigest(), bytes=len(body)); receipts.append(row)
    (HERE / 'references/github_commit.raw').write_bytes(git('cat-file', 'commit', COMMIT))
    (HERE / 'references/github_root_tree.raw').write_bytes(git('cat-file', 'tree', COMMIT + '^{tree}'))
    url = 'https://www.cicfconf.org/sites/default/files/paper_811.pdf'
    response = throttled_get(url, host_key='cicf', min_interval=1., timeout=30)
    pdf = HERE / 'references/HZZ2014_conference.pdf'; pdf.write_bytes(response.content)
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
         github_repo='https://github.com/Biplab-Ghosh/Momentum_StopLoss', github_commit=COMMIT,
         github_commit_date=git('show', '-s', '--format=%cI', COMMIT).decode().strip(),
         github_license='No LICENSE in captured root;reference read only,no code imported/copied/executed',
         upstream_implementation_is_not_independently_validated=True, receipts=receipts,
         successful_source_HTTP_GETs=sum('status' in r for r in receipts),
         successful_prior_git_blobs=2, prior_Git_blob_fetch_failure='LibreSSL SSL_ERROR_SYSCALL,no TLS disabling or identity rotation',
         SSRN_web_access='403 retained as unadmitted;no retry or bypass', market_or_action_requests=0)
    (HERE / 'source_receipts.json').write_text(json.dumps(record, indent=2) + '\n')
    print('CAPTURE_COMPLETE', COMMIT, len(pages), flush=True)


if __name__ == '__main__':
    main()
