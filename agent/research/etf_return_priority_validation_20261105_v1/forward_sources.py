"""Capture public ETF sources without rewriting earlier observed sessions."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from ..cross_market_promotion_20261104.paper_store import immutable_json
from ..factor_etf_combinations_20261105_v1.extract_issuer import extract_xml, extract_xlsx, iso

SYMBOLS = ['MTUM', 'QQQ', 'QUAL', 'SPY']
NY = ZoneInfo('America/New_York')
D = lambda x: Decimal(str(x))
ISSUER_NAMES = {'QUAL': 'iShares MSCI USA Quality Factor ETF',
                'MTUM': 'iShares MSCI USA Momentum Factor ETF'}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def source_urls(start, end):
    p1 = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
    p2 = int(datetime.fromisoformat(end).timestamp())
    urls = {s + '_quote.json': f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1={p1}&period2={p2}&interval=1d&events=div%2Csplits' for s in SYMBOLS}
    for s, portfolio in [('QUAL', '256101'), ('MTUM', '251614')]:
        urls[s + '_issuer.xls'] = ('https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document?'
            f'appSubType=ISHARES&appType=PRODUCT_PAGE&component=fundDownload&locale=en_US&portfolioId={portfolio}&targetSite=us-ishares&userType=individual')
    urls['SPY_issuer.xlsx'] = 'https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx'
    urls['QQQ_issuer.json'] = 'https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/46090E103/distribution?idType=cusip&productType=ETF'
    return urls


def request_headers(name):
    # The issuer API returns 406 for the browser User-Agent but accepts the
    # library's normal client header. Keep the same URL, CUSIP and payload.
    return {} if name == 'QQQ_issuer.json' else {'User-Agent': 'Mozilla/5.0'}


def issuer_data(directory):
    result = {}
    for s in ['QUAL', 'MTUM']:
        sheets, escaped = extract_xml(directory / (s + '_issuer.xls'))
        if ISSUER_NAMES[s] not in str(sheets['Holdings'][:5]):
            raise ValueError('Issuer identity mismatch: ' + s)
        dividends = [{'ex_date': iso(r[1]), 'pay_date': iso(r[2]), 'amount': str(D(r[3]))}
                     for r in sheets['Distributions'][1:] if r and r[0]]
        nav = {iso(r[0]): str(D(r[1])) for r in sheets['Historical'][1:] if r and r[0]}
        result[s] = {'dividends': dividends, 'nav': nav, 'parser_escaped_bare_ampersands': escaped}
    spy = [r for r in extract_xlsx(directory / 'SPY_issuer.xlsx') if r.get('B') == 'SPY']
    if not spy or {r['C'] for r in spy} != {'78462F103'}:
        raise ValueError('SPY issuer identity unavailable')
    result['SPY'] = {'dividends': [{'ex_date': iso(r['D'], '%m/%d/%Y'), 'pay_date': iso(r['F'], '%m/%d/%Y'),
        'amount': str(sum((D(r.get(k) or 0) for k in ['G', 'H', 'I']), D(0)))} for r in spy]}
    qqq = read(directory / 'QQQ_issuer.json')
    if qqq.get('cusip') != '46090E103' or qqq.get('currencyCode') != 'USD':
        raise ValueError('QQQ issuer identity mismatch')
    result['QQQ'] = {'dividends': [{'ex_date': r['exDate'], 'pay_date': r['payDate'],
        'amount': str(D(r['distributionAmountPerUnit']))} for r in qqq['distributions']]}
    for s, item in result.items():
        dates = [d['ex_date'] for d in item['dividends']]
        if len(dates) != len(set(dates)):
            raise ValueError('Repeated issuer ex date: ' + s)
        if any(D(d['amount']) < 0 or d['pay_date'] < d['ex_date'] for d in item['dividends']):
            raise ValueError('Invalid issuer dividend: ' + s)
    return result


def quote_data(path, symbol, session):
    root = read(path)['chart']
    if root.get('error') or not root.get('result') or len(root['result']) != 1:
        raise ValueError('Missing quote result: ' + symbol)
    raw = root['result'][0]
    if raw['meta'].get('symbol') != symbol or raw['meta'].get('currency') != 'USD':
        raise ValueError('Quote identity mismatch: ' + symbol)
    stamps = raw.get('timestamp', [])
    quotes = raw['indicators']['quote'][0]
    bars = {}
    for i, stamp in enumerate(stamps):
        day = datetime.fromtimestamp(stamp, timezone.utc).astimezone(NY).date().isoformat()
        if day > session:
            continue
        if day in bars:
            raise ValueError('Duplicate daily bar: ' + symbol + day)
        values = {k: quotes[k][i] for k in ['open', 'high', 'low', 'close', 'volume']}
        if any(v is None for v in values.values()):
            continue  # Missing remains absent, never forward-filled.
        bar = {k: str(D(v)) for k, v in values.items()}
        if any(not D(v).is_finite() for v in bar.values()) or min(D(bar[k]) for k in ['open', 'high', 'low', 'close']) <= 0:
            raise ValueError('Invalid quote value: ' + symbol + day)
        if D(bar['volume']) < 0 or D(bar['low']) > min(D(bar['open']), D(bar['close'])) or D(bar['high']) < max(D(bar['open']), D(bar['close'])):
            raise ValueError('Invalid OHLC/volume: ' + symbol + day)
        bars[day] = bar
    actions = {'dividends': {}, 'splits': {}}
    for kind in actions:
        for event in raw.get('events', {}).get(kind, {}).values():
            day = datetime.fromtimestamp(event['date'], timezone.utc).astimezone(NY).date().isoformat()
            if day in actions[kind]:
                raise ValueError('Repeated corporate action: ' + symbol + day)
            actions[kind][day] = event
    return bars, actions


def normalize(directory, session, previous, completed_at):
    """A same-day issuer NAV cross-check rejects a fourfold unit error."""
    issuers = issuer_data(directory)
    pack = {'session': session, 'previous_session': previous, 'captured_at_utc': completed_at,
            'bars': {}, 'dividends': {}, 'unit_checks': {}, 'source_paths': {}}
    for s in SYMBOLS:
        path = directory / (s + '_quote.json')
        bars, actions = quote_data(path, s, session)
        if session not in bars:
            raise ValueError('Completed current bar missing: ' + s + ':' + session)
        # The initial Nov 5 split occurs before this cohort has any positions.
        for day, split in actions['splits'].items():
            if day < '2026-11-05':
                continue
            if not (day == '2026-11-05' and s in ['QUAL', 'MTUM'] and D(split['numerator']) / D(split['denominator']) == 4):
                raise ValueError('Unadapted split; explicit review required: ' + s + ':' + day)
        divs = {r['ex_date']: r for r in issuers[s]['dividends'] if r['ex_date'] >= '2026-11-05'}
        for day, dividend in actions['dividends'].items():
            if '2026-11-05' <= day <= session:
                if day not in divs or abs(D(dividend['amount']) - D(divs[day]['amount'])) > D('0.00001'):
                    raise ValueError('Issuer/quote dividend disagreement: ' + s + ':' + day)
        if s in ['QUAL', 'MTUM']:
            nav = issuers[s]['nav'].get(session)
            if nav is None or D(nav) <= 0:
                raise ValueError('Same-day issuer NAV not yet available: ' + s + ':' + session)
            ratio = D(bars[session]['close']) / D(nav)
            if not D('.8') <= ratio <= D('1.2'):
                raise ValueError('Price/NAV unit mismatch: ' + s + ':' + session)
            pack['unit_checks'][s] = {'close_to_issuer_NAV': str(ratio), 'status': 'PASS_SAME_DAY_UNITS'}
        pack['bars'][s] = {d: bars[d] for d in [previous, session] if d in bars}
        pack['dividends'][s] = divs
    for path in sorted(directory.iterdir()):
        if path.name.endswith(('.json', '.xls', '.xlsx')) and path.name != 'pack.json':
            pack['source_paths'][str(path)] = sha(path)
    return pack


def capture(root, session, previous):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    directory = root / 'captures' / stamp
    directory.mkdir(parents=True, exist_ok=False)
    started = now()
    # Keep the entire forward action history visible; use only two bars for fills.
    urls = source_urls('2026-11-04', started)

    def fetch(item):
        name, url = item
        headers = request_headers(name)
        receipt = {'file': name, 'url': url, 'request_header_overrides': headers,
                   'started_at_utc': now(), 'ok': False}
        try:
            r = requests.get(url, timeout=(10, 45), headers=headers)
            path = directory / name
            path.write_bytes(r.content)
            receipt.update(http_status=r.status_code, bytes=len(r.content), sha256=sha(path), final_url=r.url)
            r.raise_for_status()
            receipt['ok'] = True
        except Exception as error:
            receipt['error'] = type(error).__name__ + ': ' + str(error)
        receipt['finished_at_utc'] = now()
        return receipt

    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(fetch, urls.items()))
    immutable_json(directory / 'receipts.json', receipts)
    if not all(r['ok'] for r in receipts):
        raise ValueError('Source download incomplete; receipts retained: ' + str(directory))
    try:
        pack = normalize(directory, session, previous, now())
    except Exception as error:
        immutable_json(directory / 'normalization_failure.json', {'at_utc': now(), 'error': str(error)})
        raise
    immutable_json(directory / 'pack.json', pack)
    return directory / 'pack.json'
