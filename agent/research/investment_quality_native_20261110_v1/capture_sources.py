"""Capture public primary-source bytes and accurately label platform access."""
import os
from pathlib import Path
import sys
import urllib.request
from common import HERE, ROOT, save, sha


def main():
    out = HERE / 'runtime/sources_v1'
    out.mkdir(parents=True, exist_ok=False)
    commit = '9f053398c4995651d822e90d81526d0644c6f3e5'
    base = f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/'
    jobs = [
        ('AssetGrowth.py', base + 'Signals/pyCode/Predictors/AssetGrowth.py'),
        ('GP.py', base + 'Signals/pyCode/Predictors/GP.py'),
        ('LICENSE', base + 'LICENSE'),
        ('novy_marx.pdf', 'https://www.nber.org/system/files/working_papers/w15940/w15940.pdf'),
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
    catalog = {'github': {'repo': 'OpenSourceAP/CrossSection', 'commit': commit,
                         'role': 'Definition reference only; GPL code not copied or executed'},
               'formula_owners': ['Cooper, Gulen, Schill (2008)', 'Novy-Marx (2013), NBER 2010 working version'],
               'captures': rows,
               'native_components_reused': ['fund_asset_growth', 'fund_gross_profitability', 'core_momentum_252_21'],
               'social_sources': 'Prior social_multifactor source catalog retained; no new posts or video claims in this batch',
               'reproduction': False,
               'local_adaptations': ['Same SEC filing annual asset comparatives instead of Compustat monthly lag12',
                                     'Monthly admitted filing snapshots, not complete daily filing events',
                                     'Fixed 2022 GICS Financials exclusion instead of SIC6000-6999',
                                     'Same-filing reported or revenue-minus-COGS gross profit; conflicts unknown']}
    save(HERE / 'sources.json', catalog)
    # Invoke the owning ingestion API on the actual PDF if retrieved. No claim
    # that an original PDF was read if the endpoint returned an error page.
    pdf = out / 'novy_marx.pdf'
    if pdf.exists() and pdf.read_bytes().startswith(b'%PDF'):
        os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
        sys.path.insert(0, str(ROOT / 'agent'))
        from src.config.accessor import reset_env_config
        reset_env_config()
        from src.tools.doc_reader_tool import DocReaderTool
        import json
        receipt = json.loads(DocReaderTool().execute(file_path=str(pdf), pages='1-8'))
        save(out / 'read_document_receipt.json', receipt)
        print('PDF_INGEST', receipt.get('status'), 'receipt saved', flush=True)
    print('CAPTURES', [(r['name'], r['status'], r.get('bytes')) for r in rows], flush=True)


if __name__ == '__main__':
    main()
