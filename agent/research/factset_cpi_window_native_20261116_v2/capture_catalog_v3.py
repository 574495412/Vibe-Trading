"""Original public Economics listing discovery and bounded original captures."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil

from bs4 import BeautifulSoup
import requests

from backtest.loaders._http import throttled_get

HERE = Path(__file__).resolve().parent


def save(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def capture(url, stem):
    protocol = json.loads((HERE / 'protocol.json').read_text())
    if shutil.disk_usage(HERE).free < json.loads((HERE / 'storage_only_continuation_v3.json').read_text())['new_storage_contract']['minimum_free_bytes']:
        raise RuntimeError('frozen disk floor')
    receipt = dict(url=url, requested_at=datetime.now(timezone.utc).isoformat())
    path = HERE / 'catalog' / (stem + '.html')
    body = bytearray()
    try:
        with throttled_get(url, host_key='factset_consensus_source', min_interval=1,
                           timeout=25, stream=True) as response:
            receipt.update(status=response.status_code, final_url=response.url)
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > 2097152:
                    raise ValueError('over_frozen_body_limit')
    except (requests.RequestException, ValueError) as error:
        receipt['error'] = str(error)
    with path.open('xb') as stream:
        stream.write(body)
    receipt.update(path=str(path), bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                   complete='error' not in receipt, completed_at=datetime.now(timezone.utc).isoformat())
    save(path.with_suffix('.receipt.json'), receipt)
    if receipt.get('status') in (403, 429):
        raise RuntimeError('source_access_stop;receipt preserved')
    return receipt, bytes(body)


def main():
    (HERE / 'catalog').mkdir(exist_ok=False)
    receipts, links = [], set()
    for page in range(1, 12):
        url = 'https://insight.factset.com/topic/economics' + (f'/page/{page}' if page > 1 else '')
        receipt, body = capture(url, 'economics_' + str(page))
        receipts.append(receipt)
        if receipt.get('status') != 200 or not receipt['complete']:
            continue
        soup = BeautifulSoup(body, 'html.parser')
        current = {a.get('href', '').split('?')[0] for a in soup.select('a[href]')
                   if a.get('href', '').startswith('https://insight.factset.com/consumer-price-index-cpi-for-')}
        links |= current
        print('catalog', page, len(current), len(links), flush=True)
    wanted = set(json.loads((HERE / 'protocol.json').read_text())['reference_periods'])
    entries = []
    months = {name.lower(): str(i).zfill(2) for i, name in enumerate(
        ['January','February','March','April','May','June','July','August','September','October','November','December'], 1)}
    for url in sorted(links):
        m = re.search(r'/consumer-price-index-cpi-for-([a-z]+)-(\d{4})-', url)
        if m and m[1] in months:
            period = m[2] + '-' + months[m[1]]
            if period in wanted:
                entries.append(dict(reference_period=period, source_url=url))
    save(HERE / 'catalog_results.json', dict(receipts=receipts, entries=entries,
        discovered_reference_months=len({r['reference_period'] for r in entries}),
        not_discovered_reference_months=sorted(wanted - {r['reference_period'] for r in entries}),
        current_url_catalog_not_historical_availability=True, historical_absence_certified=False))


if __name__ == '__main__':
    main()
