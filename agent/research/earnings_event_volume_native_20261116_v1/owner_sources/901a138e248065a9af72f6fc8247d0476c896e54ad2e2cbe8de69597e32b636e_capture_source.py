"""Capture one public primary paper; no quote/text provider retry or outcomes."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import urllib.request

HERE = Path(__file__).resolve().parent


def main():
    folder = HERE / 'references'
    folder.mkdir(exist_ok=False)
    url = 'https://archive.nyu.edu/jspui/bitstream/2451/27578/2/SSRN-id1122463.pdf'
    receipt = dict(url=url, captured_at=datetime.now(timezone.utc).isoformat(), requests=1,
                   source='Lerman, Livnat, Mendenhall; April 18 2008 working paper',
                   retries=0, github_implementation_claim=False)
    try:
        with urllib.request.urlopen(url, timeout=45) as response:
            body = response.read()
            receipt.update(status=response.status, content_type=response.headers.get('Content-Type'),
                           final_url=response.url)
    except Exception as error:
        receipt.update(error=repr(error))
        (HERE / 'source_receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        raise
    assert receipt['status'] == 200 and body.startswith(b'%PDF')
    target = folder / 'LLM2008.pdf'
    target.write_bytes(body)
    receipt.update(path=str(target), bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    (HERE / 'source_receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    from pypdf import PdfReader
    reader = PdfReader(target)
    assert len(reader.pages) == 43
    # Only the definition/sample pages; retain original PDF for full inspection.
    excerpt = '\n\n'.join('PDF page ' + str(i + 1) + '\n' + reader.pages[i].extract_text()
                          for i in [13, 14, 15, 17])
    (folder / 'source_definition.txt').write_text(excerpt)
    print('SOURCE_CAPTURED', len(body), receipt['sha256'], flush=True)


if __name__ == '__main__':
    main()
