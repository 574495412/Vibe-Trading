"""Capture public primary-source bytes and accurately label platform access."""
import os
from pathlib import Path
import sys
import urllib.request
from common import HERE, ROOT, save, sha


def main():
    out = HERE / 'runtime/sources_v1'
    out.mkdir(parents=True, exist_ok=False)
    commit = '91c903e71c1d0f1b9015f18551fadbb60bcad132'
    base = f'https://raw.githubusercontent.com/stefan-jansen/machine-learning-for-trading/{commit}/'
    jobs = [
        ('github_characteristics.py', base + '04_fundamental_alternative_data/01_academic_characteristics.py'),
        ('github_README.md', base + '04_fundamental_alternative_data/README.md'),
        ('github_LICENSE', base + 'LICENSE'),
        ('vlab.html', 'https://vlab.stern.nyu.edu/docs/liquidity/ILLIQ-HIST'),
        ('author_interview.html', 'https://rationalreminder.ca/podcast/264'),
        ('amihud_2000.pdf', 'https://w4.stern.nyu.edu/finance/docs/WP/2000/pdf/wpa00041.pdf'),
    ]
    rows = []
    for name, url in jobs:
        row = {'url': url, 'name': name}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Vibe-Trading-public-research'}), timeout=25) as response:
                data = response.read()
                path = out / name
                path.write_bytes(data)
                row.update(status=response.status, path=str(path), sha256=sha(path), bytes=len(data))
        except Exception as exc:
            row.update(status='fetch_failed', error_type=type(exc).__name__)
        rows.append(row)
    catalog = {'github': {'repo': 'stefan-jansen/machine-learning-for-trading', 'commit': commit,
                         'role': 'Inspect existing academic-characteristic implementation/data contracts; not an Amihud code port or paper return reproduction'},
               'formula_owner': 'Amihud (2002); 22-day smoothing from NYU V-Lab, locally implemented',
               'youtube': {'url': 'https://www.youtube.com/watch?v=Fqpgoitfxis', 'status': 'search_metadata_only_direct_fetch_failed',
                           'author_transcript_substitute': 'https://rationalreminder.ca/podcast/264', 'same_recording': False},
               'x': {'url': 'https://x.com/Robeco', 'status': '403_forbidden', 'posts_studied': 0},
               'douyin': {'url': 'https://jingxuan.douyin.com/m/video/7620389809084828964', 'author': '阿宽', 'published': '2026-03-23',
                          'status': 'public_description_read_no_video_or_transcript', 'role': 'Workflow idea only; no formulas or audited returns obtained'},
               'captures': rows, 'social_return_claims_used_as_evidence': False}
    save(HERE / 'sources.json', catalog)
    # Invoke the owning ingestion API on the actual PDF if retrieved. No claim
    # that an original PDF was read if the endpoint returned an error page.
    pdf = out / 'amihud_2000.pdf'
    if pdf.exists() and pdf.read_bytes().startswith(b'%PDF'):
        os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
        sys.path.insert(0, str(ROOT / 'agent'))
        from src.config.accessor import reset_env_config
        reset_env_config()
        from src.tools.doc_reader_tool import DocReaderTool
        import json
        receipt = json.loads(DocReaderTool().execute(file_path=str(pdf), pages='1-4'))
        save(out / 'read_document_receipt.json', receipt)
        print('PDF_INGEST', receipt.get('status'), 'receipt saved', flush=True)
    print('CAPTURES', [(r['name'], r['status'], r.get('bytes')) for r in rows], flush=True)


if __name__ == '__main__':
    main()
