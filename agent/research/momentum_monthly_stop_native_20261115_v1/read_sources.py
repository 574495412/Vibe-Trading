"""Native reader continuation over already captured bytes; no network calls."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
from src.config.accessor import reset_env_config
reset_env_config()
from src.tools.doc_reader_tool import DocReaderTool


def main():
    repo = HERE / 'references/github.git'; commit = '93787152b509140e840020a6ccd2cc913d904c2c'
    receipts = []
    for name in ['README.md', 'config.py', 'stop_loss.py', 'stop_loss_monitor.py', 'backtester.py']:
        body = (HERE / 'references' / ('github_' + name)).read_bytes()
        oid = subprocess.check_output(['git', '--git-dir=' + str(repo), 'rev-parse', commit + ':' + name], text=True).strip()
        assert hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        receipts.append(dict(source=name, git_blob=oid, sha256=hashlib.sha256(body).hexdigest(), bytes=len(body)))
    pdf = HERE / 'references/HZZ2014_conference.pdf'; body = pdf.read_bytes(); assert body.startswith(b'%PDF')
    receipts.append(dict(url='https://www.cicfconf.org/sites/default/files/paper_811.pdf',
        sha256=hashlib.sha256(body).hexdigest(), bytes=len(body),
        status_evidence='Prior capture_recovery progressed beyond assertHTTP200/PDFmagic to reader-root rejection;headers not persisted',
        successful_asserted_HTTP_status=200))
    pages = []
    for page in range(1, 44):
        r = json.loads(DocReaderTool().execute(file_path=str(pdf), pages=str(page)))
        pages.append(dict(page=page, result=r))
        (HERE / 'references/native_document_pages.json').write_text(json.dumps(pages, ensure_ascii=False, indent=2) + '\n')
        assert r['status'] == 'ok' and not r['truncated'], (page, r.get('error'))
    record = dict(primary_paper='HZZ October2014 primary CICF conference manuscript;not2016revision',
         github_repo='https://github.com/Biplab-Ghosh/Momentum_StopLoss', github_commit=commit,
         github_license='NoLICENSE in captured root;reference only,no code copying/import/execution',
         github_is_not_validated_mature_strategy=True, receipts=receipts,
         successful_asserted_source_HTTP_GETs=4, successful_prior_git_blobs=2,
         native_reader_pages=len(pages), native_reader_issues=[r['page'] for r in pages if r['result'].get('ocr_quality',{}).get('quality_flag') not in [None,'good']],
         initial_Git_fetch_failure='TLS SSL_ERROR_SYSCALL;ordinaryrawHTTPSfallback withGitblobhash;noTLSoverride',
         second_attempt_failure='Native reader correctly rejected outside default roots;explicit process-local allowed study directory then cached-only read',
         SSRN='Web403;unadmitted,no retries', market_or_action_requests=0)
    (HERE / 'source_receipts.json').write_text(json.dumps(record, indent=2) + '\n')
    print('NATIVE_SOURCE_READ_COMPLETE', len(pages), record['native_reader_issues'], flush=True)


if __name__ == '__main__':
    main()
