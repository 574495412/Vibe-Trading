"""Bounded source preparation; never imports or executes upstream R code."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from backtest.loaders._http import throttled_get

HERE = Path(__file__).resolve().parent
COMMIT = '90838a5600a91658d944d2f0e7d6de003818afcc'
REPO = HERE / 'references/quanteda.git'


def git(*args):
    return subprocess.check_output(['git', '--git-dir=' + str(REPO), *args], timeout=120)


def main():
    receipts = []
    names = {
        'sources/Loughran-McDonald/Loughran_and_McDonald_2014.cat': 'LM2014.cat',
        'sources/Loughran-McDonald/create-data_dictionary_LoughranMcDonald.R': 'create_dictionary.R',
        'man/data_dictionary_LoughranMcDonald.Rd': 'dictionary.Rd',
        'DESCRIPTION': 'DESCRIPTION',
        'README.md': 'README.md',
    }
    for source, name in names.items():
        body = git('show', COMMIT + ':' + source)
        path = HERE / 'references' / name
        path.write_bytes(body)
        oid = git('rev-parse', COMMIT + ':' + source).decode().strip()
        assert hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        receipts.append(dict(source=source, path=str(path), bytes=len(body), git_blob=oid,
                             sha256=hashlib.sha256(body).hexdigest()))
    commit = git('cat-file', 'commit', COMMIT)
    assert hashlib.sha1(b'commit ' + str(len(commit)).encode() + b'\0' + commit).hexdigest() == COMMIT
    (HERE / 'references/pinned_commit.raw').write_bytes(commit)
    trees = []
    for tree_path in ['', 'sources', 'sources/Loughran-McDonald']:
        oid = git('rev-parse', COMMIT + (':' + tree_path if tree_path else '^{tree}')).decode().strip()
        body = git('cat-file', 'tree', oid)
        assert hashlib.sha1(b'tree ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        name = 'tree_' + (tree_path.replace('/', '_') or 'root') + '.raw'
        (HERE / 'references' / name).write_bytes(body)
        trees.append(dict(path=tree_path, oid=oid, file=name))
    url = 'https://sraf.nd.edu/loughranmcdonald-master-dictionary/'
    response = throttled_get(url, host_key='sraf', min_interval=1., timeout=30)
    body = response.content
    (HERE / 'references/author_dictionary_page.html').write_bytes(body)
    receipts.append(dict(url=url, returned_url=response.url, status=response.status_code,
                         bytes=len(body), sha256=hashlib.sha256(body).hexdigest()))
    assert response.status_code == 200
    record = dict(captured_at=datetime.now(timezone.utc).isoformat(),
                  git_remote='https://github.com/quanteda/quanteda.sentiment.git', commit=COMMIT,
                  commit_date=git('show', '-s', '--format=%cI', COMMIT).decode().strip(),
                  code_version='quanteda.sentiment0.3/GPL3;reference only,not executed',
                  lexicon='LM2014 as distributed by quanteda;third-party transcription,not current2025dictionary',
                  dictionary_terms='Author website:free academic research;commercial license separate. Local research only;no deployment or commercial-rights claim.',
                  receipts=receipts, trees=trees, new_financial_or_market_requests=0,
                  source_http_requests=1, git_operations_separate=True)
    (HERE / 'source_receipts.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({k: record[k] for k in ['commit', 'commit_date', 'source_http_requests']}), flush=True)


if __name__ == '__main__':
    main()
