"""Bounded original-source capture; no forecast or return computation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

import requests
from backtest.loaders._http import throttled_get

HERE = Path(__file__).resolve().parent


def save(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def main():
    protocol = json.loads((HERE / 'protocol.json').read_text())
    out = HERE / 'sources'
    out.mkdir(exist_ok=False)
    config = protocol['source_capture']
    receipts = []
    stop = None
    for source in protocol['sources']:
        if shutil.disk_usage(HERE).free < config['disk_floor_bytes']:
            stop = 'disk_floor'
            break
        receipt = dict(**source, requested_at=datetime.now(timezone.utc).isoformat())
        try:
            with throttled_get(source['source_url'], host_key='factset_consensus_source',
                               min_interval=config['min_interval_seconds'],
                               timeout=25, stream=True) as response:
                receipt.update(status=response.status_code, final_url=response.url,
                               content_type=response.headers.get('Content-Type'))
                body = bytearray()
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > config['max_bytes_per_document']:
                        raise ValueError('Document exceeds frozen size limit')
                path = out / (source['reference_period'] + '.html')
                with path.open('xb') as stream:
                    stream.write(body)
                receipt.update(path=str(path), bytes=len(body),
                               sha256=hashlib.sha256(body).hexdigest())
                if response.status_code in config['stop_statuses']:
                    stop = 'source_access_stop'
        except (requests.RequestException, ValueError) as error:
            receipt['error'] = str(error)
        receipt['completed_at'] = datetime.now(timezone.utc).isoformat()
        receipts.append(receipt)
        save(out / (source['reference_period'] + '.receipt.json'), receipt)
        print(source['reference_period'], receipt.get('status'), receipt.get('bytes'), flush=True)
        if stop:
            break
    save(HERE / 'capture_results.json', dict(receipts=receipts, stop=stop,
        attempted=len(receipts), unattempted=protocol['sources'][len(receipts):],
        new_market_requests=0, new_dividend_action_requests=0))


if __name__ == '__main__':
    main()
