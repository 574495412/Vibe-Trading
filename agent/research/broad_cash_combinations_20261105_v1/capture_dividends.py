"""Download data-only Nasdaq histories for the preregistered target union."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import json
import requests
from .register import HERE, read, save, sha

ALIASES = {'ABC': 'COR', 'FLT': 'CPAY', 'PKI': 'RVTY', 'MMC': 'MRSH', 'RE': 'EG',
    'CDAY': 'DAY', 'BK': 'BNY', 'PEAK': 'DOC'}


def capture(job):
    symbol, endpoint, asset = job
    folder = HERE / 'nasdaq_capture'
    body = folder / (symbol + '_' + endpoint + '.json')
    receipt = body.with_suffix('.receipt.json')
    if receipt.exists():
        record = read(receipt)
        assert sha(body) == record['sha256']
        return record
    url = f'https://api.nasdaq.com/api/quote/{symbol}/{endpoint}?assetclass={asset}&limit=9999'
    record = {'symbol': symbol, 'endpoint': endpoint, 'url': url,
        'requested_at_utc': datetime.now(timezone.utc).isoformat(), 'source_role': 'NASDAQ_PUBLISHED_DATA_NOT_BROKER_RECEIPT'}
    try:
        response = requests.get(url, headers={'User-Agent': 'Mozilla/5.0',
            'Accept': 'application/json, text/plain, */*', 'Origin': 'https://www.nasdaq.com'}, timeout=25)
        if len(response.content) > 4_000_000:
            raise ValueError('Response larger than expected')
        with body.open('xb') as stream:
            stream.write(response.content)
        record.update(status=response.status_code, bytes=len(response.content), sha256=sha(body),
            file=str(body), received_at_utc=datetime.now(timezone.utc).isoformat())
        try:
            data = response.json()
            record['json_status'] = data.get('status')
            record['has_data'] = data.get('data') is not None
            if endpoint == 'dividends':
                rows = ((data.get('data') or {}).get('dividends') or {}).get('rows')
                record['row_count'] = len(rows) if rows is not None else None
        except ValueError:
            record['json_parse_failed'] = True
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
        if not body.exists():
            body.write_bytes(b'')
        record.update(file=str(body), sha256=sha(body))
    save(receipt, record)
    return record


def run():
    requirements = read(HERE / 'execution_requirements.json')
    folder = HERE / 'nasdaq_capture'
    folder.mkdir(exist_ok=True)
    symbols = sorted(set(requirements['security_union']) | {v for k, v in ALIASES.items() if k in requirements['security_union']})
    jobs = [(s, endpoint, 'etf' if s in ['SPY', 'QQQ'] else 'stocks') for s in symbols for endpoint in ['info', 'dividends']]
    plan = folder / 'plan.json'
    if not plan.exists():
        save(plan, {'frozen_at_utc': datetime.now(timezone.utc).isoformat(), 'requirements_sha256': sha(HERE / 'execution_requirements.json'),
            'symbols': symbols, 'aliases_for_inspection_only': ALIASES,
            'jobs': jobs, 'code_sha256': sha(__file__), 'automatic_data_admission': False,
            'license': 'Public publisher responses retained locally for source inspection; redistribution rights not established.',
            'external_code_executed': False, 'orders_enabled': False})
    assert read(plan)['jobs'] == [list(j) for j in jobs]
    records = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for future in as_completed([executor.submit(capture, job) for job in jobs]):
            records.append(future.result())
            if len(records) % 100 == 0:
                print({'completed': len(records), 'total': len(jobs)}, flush=True)
    summary = {'captured_at_utc': datetime.now(timezone.utc).isoformat(), 'plan_sha256': sha(plan),
        'responses': sorted(records, key=lambda r: (r['symbol'], r['endpoint'])),
        'counts': {'requested': len(jobs), 'http200': sum(r.get('status') == 200 for r in records),
            'with_data': sum(bool(r.get('has_data')) for r in records), 'errors': sum('error' in r for r in records)},
        'admission': 'UNREVIEWED', 'orders_enabled': False}
    save(folder / 'summary.json', summary)
    print(summary['counts'])


if __name__ == '__main__':
    run()
