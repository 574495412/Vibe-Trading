"""Pin source definitions; do not run upstream strategy engines."""
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
from common import HERE, ROOT, save, sha


def main():
    out = HERE / 'runtime/sources_v1'
    out.mkdir(parents=True, exist_ok=False)
    revision = '54355232463878d2eebb91fe0ee5fa7fa1f5976c'
    repo = ROOT.parent / 'qlib'
    rows = []
    for name in ['qlib/contrib/strategy/signal_strategy.py', 'LICENSE']:
        content = subprocess.check_output(['git', '-C', str(repo), 'show', revision + ':' + name])
        path = out / Path(name).name
        path.write_bytes(content)
        rows.append({'repo': 'microsoft/qlib', 'revision': revision, 'file': name,
                     'path': str(path), 'sha256': sha(path), 'source': 'local git object, upstream implementation not executed'})
    pdf = out / 'w20984.pdf'
    url = 'https://www.nber.org/system/files/working_papers/w20984/w20984.pdf'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Vibe-Trading-public-research'}), timeout=25) as response:
            pdf.write_bytes(response.read())
            rows.append({'url': url, 'path': str(pdf), 'sha256': sha(pdf), 'status': response.status})
    except Exception as exc:
        rows.append({'url': url, 'status': 'fetch_failed', 'error_type': type(exc).__name__})
    catalog = {'captures': rows, 'qlib_role': 'TopkDropout reference only; TopK10/Drop1 native whole-share cash adaptation',
               'local_factor_definitions': ['12-1 total-return momentum', '231/126/21 equal-window acceleration',
                                             'accepted+1h, completed four-session filing-window market-adjusted return'],
               'paper_reproduction': False, 'prior_outcomes_used_to_choose_reference': True,
               'social_access': {'x': 'Additional targeted searches returned no relevant factor evidence; no new posts claimed',
                                 'youtube_douyin': 'Earlier catalog and its metadata/public-description restrictions retained; no new video claimed'}}
    save(HERE / 'source_catalog.json', catalog)
    if pdf.exists() and pdf.read_bytes().startswith(b'%PDF'):
        os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
        sys.path.insert(0, str(ROOT / 'agent'))
        from src.config.accessor import reset_env_config
        reset_env_config()
        from src.tools.doc_reader_tool import DocReaderTool
        receipt = json.loads(DocReaderTool().execute(file_path=str(pdf), pages='1-10'))
        save(out / 'read_document_receipt.json', receipt)
        print('PDF', receipt.get('status'), receipt.get('pages_read'), '/', receipt.get('total_pages'), flush=True)
    print('SOURCES', [(r.get('file', r.get('url')), r.get('status', 'pinned')) for r in rows], flush=True)


if __name__ == '__main__':
    main()
