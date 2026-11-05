"""Download public data only; never execute externally supplied code."""
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import requests

HERE = Path(__file__).resolve().parent
IDS = {'QUAL': '256101', 'MTUM': '251614', 'USMV': '239695', 'VLUE': '251616'}


def main():
    out = HERE/'capture'; out.mkdir(exist_ok=False)
    jobs = []
    for symbol in list(IDS) + ['SPY', 'QQQ']:
        jobs.append((symbol + '_yahoo.json', f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=1356998400&period2=1793923200&interval=1d&events=div%2Csplits&includeAdjustedClose=true'))
    for symbol, number in IDS.items():
        jobs.append((symbol + '_issuer.xls', f'https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document?appSubType=ISHARES&appType=PRODUCT_PAGE&component=fundDownload&locale=en_US&portfolioId={number}&targetSite=us-ishares&userType=individual'))
    def fetch(item):
        name, url = item
        record = {'file': name, 'url': url, 'began_at_utc': datetime.now(timezone.utc).isoformat()}
        try:
            r = requests.get(url, headers={'User-Agent': 'Mozilla/5.0 Vibe-Trading public research'}, timeout=(15, 45))
            (out/name).write_bytes(r.content)
            record.update(status=r.status_code, bytes=len(r.content), sha256=hashlib.sha256(r.content).hexdigest(), content_type=r.headers.get('Content-Type'))
        except requests.RequestException as exc:
            record['error_type'] = type(exc).__name__
        record['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        print(json.dumps(record), flush=True)
        return record
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(fetch, jobs))
    (out/'receipts.json').write_text(json.dumps(rows, indent=2)+'\n')


if __name__ == '__main__':
    main()
