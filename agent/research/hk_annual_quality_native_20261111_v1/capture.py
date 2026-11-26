"""Fetch each frozen public PDF once; stop on denial, preserve every receipt."""
import argparse
from datetime import datetime, timezone
import time
from urllib.parse import urlparse

import requests
import pypdfium2 as pdfium

from common import HERE, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True)
    args = parser.parse_args()
    protocol = read(HERE / 'protocol.json')
    assert sha(HERE / 'protocol.json') == read(HERE / 'freeze_receipt.json')['protocol_sha256']
    out = HERE / 'runtime' / args.batch
    out.mkdir(parents=True, exist_ok=False)
    session = requests.Session()
    session.headers.update({'User-Agent': 'Vibe-Trading-Public-Research/0.1', 'Accept': 'application/pdf'})
    manifest = dict(started_at=datetime.now(timezone.utc).isoformat(), protocol_sha256=sha(HERE / 'protocol.json'),
                    fixed_identity=True, retries=0, proxy_rotation=False, request_interval_seconds=1.,
                    documents=[], status='running')
    last = 0.
    try:
        for row in protocol['source_documents']:
            url = row['document_url']
            parsed = urlparse(url)
            assert parsed.hostname == 'www1.hkexnews.hk' and parsed.path.endswith('.pdf')
            target = out / row['symbol'] / row['news_id']
            target.mkdir(parents=True, exist_ok=False)
            time.sleep(max(0., 1. - (time.monotonic() - last)))
            last = time.monotonic()
            receipt = dict(symbol=row['symbol'], news_id=row['news_id'], url=url,
                           captured_at=datetime.now(timezone.utc).isoformat(), release_utc=row['release_utc'])
            try:
                response = session.get(url, timeout=(15, 45), stream=True, allow_redirects=False)
                receipt.update(http_status=response.status_code, content_type=response.headers.get('Content-Type'),
                               content_length=response.headers.get('Content-Length'))
                data = bytearray()
                for block in response.iter_content(65536):
                    data.extend(block)
                    if len(data) > 40 * 1024 * 1024:
                        raise ValueError('Public document exceeds frozen 40MiB per-file limit')
                response.close()
                if response.status_code != 200 or not data.startswith(b'%PDF-'):
                    (target / 'rejected_response.bin').write_bytes(data)
                    raise ValueError('Non-PDF or rejected response; stop without retry/identity change')
                file = target / 'original.pdf'
                file.write_bytes(data)
                receipt.update(path=str(file), sha256=sha(file), bytes=len(data))
                pdf = pdfium.PdfDocument(str(file))
                pages = []
                for number in range(len(pdf)):
                    page = pdf[number]
                    text_page = page.get_textpage()
                    text = text_page.get_text_range()
                    pages.append(dict(page=number+1, text=text))
                    text_page.close()
                    page.close()
                pdf.close()
                save(target / 'pages.json', pages)
                receipt.update(pages=len(pages), text_path=str(target/'pages.json'), text_sha256=sha(target/'pages.json'),
                               status='captured_text_index_unreviewed', text_index_not_a_claim_of_full_reading=True)
            except Exception as exc:
                receipt.update(status='failed', error_type=type(exc).__name__, reason=str(exc)[:300])
                raise
            finally:
                save(target / 'receipt.json', receipt)
                manifest['documents'].append(receipt)
                save(out / 'manifest.json', manifest)
            print(row['symbol'], row['collection_year'], row['news_id'], receipt['pages'], 'pages captured', flush=True)
        manifest['status'] = 'complete_source_capture_not_financial_admission'
    except Exception as exc:
        manifest.update(status='incomplete', error_type=type(exc).__name__, reason=str(exc)[:300])
        raise
    finally:
        session.close()
        manifest['finished_at'] = datetime.now(timezone.utc).isoformat()
        save(out / 'manifest.json', manifest)
        save(HERE / ('capture_' + args.batch + '.json'), manifest)


if __name__ == '__main__':
    main()
