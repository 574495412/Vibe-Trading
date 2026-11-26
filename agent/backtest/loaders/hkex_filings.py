"""Local HKEX public title-search input extension, not a historical-vintage feed.

Uses the ordinary public form and JSON endpoint with one fixed HTTP identity.
It neither executes third-party clients nor calculates factors/account returns.
Current cancellations/classifications never become invented historical clocks.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import requests

BASE = 'https://www1.hkexnews.hk'
SEARCH = BASE + '/search/titlesearch.xhtml'
HK = ZoneInfo('Asia/Hong_Kong')


def stock_code(value: str) -> str:
    """Format observed numeric HK symbols; never infer another issuer's code."""
    if re.fullmatch(r'\d{4}\.HK', value):
        return value[:4].zfill(5)
    if re.fullmatch(r'\d{5}', value):
        return value
    raise ValueError('Require four-digit .HK symbol or exact five-digit HKEX code')


def _plain(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError('Expected public search string field')
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', value)).split())


def parse_identity(text: str, code: str) -> dict:
    match = re.fullmatch(r'\s*callback\((.*)\);?\s*', text, re.S)
    if not match:
        raise ValueError('Unexpected prefix JSONP envelope')
    data = json.loads(match.group(1))
    matches = [x for x in data.get('stockInfo', []) if x.get('code') == stock_code(code)]
    if len(matches) != 1 or not str(matches[0].get('stockId', '')).isdigit():
        raise ValueError('Exact current search identity missing or ambiguous')
    return matches[0]


def parse_record(row: dict, *, code: str, start: date, end: date, language: str) -> dict:
    """Retain each NEWS_ID/language row, including current cancellation labels."""
    if language not in {'E', 'C'}:
        raise ValueError('Unsupported search language')
    codes = _plain(row.get('STOCK_CODE')).split()
    if stock_code(code) not in codes or any(not re.fullmatch(r'\d{5}', x) for x in codes):
        raise ValueError('Record does not contain requested exact stock code')
    clock = _plain(row.get('DATE_TIME'))
    if not re.fullmatch(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}', clock):
        raise ValueError('Missing exact minute-level publication clock')
    stamp = datetime.strptime(clock, '%d/%m/%Y %H:%M').replace(tzinfo=HK)
    if not start <= stamp.date() <= end:
        raise ValueError('Server returned release outside requested date window')
    news = str(row.get('NEWS_ID', ''))
    if not news.isdigit():
        raise ValueError('Missing publication identity')
    document = urljoin(BASE, html.unescape(row.get('FILE_LINK', '')))
    parsed = urlparse(document)
    if (parsed.scheme != 'https' or parsed.hostname != 'www1.hkexnews.hk'
            or not parsed.path.startswith('/listedco/listconews/')):
        raise ValueError('Unexpected public document location')
    return {
        'news_id': news, 'language': language, 'stock_code': stock_code(code),
        'displayed_codes': codes, 'release_hk': stamp.isoformat(),
        'release_utc': stamp.astimezone(timezone.utc).isoformat(),
        'title': _plain(row.get('TITLE')), 'classification': _plain(row.get('LONG_TEXT')),
        'document_url': document,
        'historical_revision_clock': None, 'historical_vintage_certified': False,
        'raw': row,
    }


def validate_page(data: dict, *, code: str, start: date, end: date,
                  language: str, previous: list[dict] | None = None) -> tuple[list[dict], bool, int]:
    """Require explicit counts, terminal flags and stable cumulative pagination."""
    if type(data.get('hasNextRow')) is not bool or data.get('lang') != language:
        raise ValueError('Missing explicit pagination/language contract')
    raw = data.get('result')
    if isinstance(raw, str):
        rows = json.loads(raw)
    else:
        rows = raw
    # The public endpoint may encode an empty result as null, but only explicit
    # zero counts and terminal flags can establish an empty complete window.
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError('Unexpected result-list contract')
    def count(key):
        value = data.get(key)
        if isinstance(value, bool) or not re.fullmatch(r'\d+', str(value)):
            raise ValueError('Missing or invalid pagination count: ' + key)
        return int(value)
    total, loaded = count('recordCnt'), count('loadedRecord')
    if loaded != len(rows) or total < loaded:
        raise ValueError('Pagination counts contradict returned records')
    if previous is not None and rows[:len(previous)] != previous:
        raise ValueError('Cumulative pagination prefix changed')
    ids = [(str(x.get('NEWS_ID')), language) for x in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate publication identity in search page')
    for row in rows:
        if str(row.get('TOTAL_COUNT')) != str(total):
            raise ValueError('Row total contradicts envelope count')
        parse_record(row, code=code, start=start, end=end, language=language)
    more = data['hasNextRow']
    if more != (loaded < total):
        raise ValueError('Terminal flag contradicts total count')
    if previous is not None and more and len(rows) <= len(previous):
        raise ValueError('Pagination did not advance')
    return rows, more, total


class HKEXFilingsClient:
    """Bounded, serialized public metadata collector with immutable raw receipts.

    A rejected/non-JSON response fails the query. No challenge bypass, identity
    rotation or silent retry is provided. Callers decide any later retry and
    preserve failed directories. Each window directory must be new.
    """
    def __init__(self, *, interval_seconds: float = 1.0, timeout: float = 30):
        if interval_seconds < .75 or timeout <= 0:
            raise ValueError('Use a bounded timeout and at least .75s request interval')
        self.session = requests.Session()
        self.session.headers['User-Agent'] = 'Vibe-Trading public research data check'
        self.interval = interval_seconds
        self.timeout = timeout
        self._last = 0.0

    def close(self):
        self.session.close()

    def _request(self, method: str, url: str, **kwargs):
        time.sleep(max(0., self.interval - (time.monotonic() - self._last)))
        self._last = time.monotonic()
        response = self.session.request(method, url, timeout=self.timeout, **kwargs)
        response.raise_for_status()
        if urlparse(response.url).hostname != 'www1.hkexnews.hk':
            raise ValueError('Unexpected public-response host')
        return response

    def identity(self, symbol: str, out: Path) -> dict:
        out = Path(out); out.mkdir(parents=True, exist_ok=False)
        response = self._request('GET', BASE + '/search/prefix.do', params={
            'callback': 'callback', 'lang': 'EN', 'type': 'A',
            'name': stock_code(symbol), 'market': 'SEHK'})
        (out / 'prefix.txt').write_bytes(response.content)
        result = parse_identity(response.text, symbol)
        (out / 'identity.json').write_text(json.dumps(result, indent=2))
        return result

    def window(self, identity: dict, start: date, end: date, out: Path, *,
               language: str = 'E', limits: tuple[int, ...] = (100, 500, 1000)) -> list[dict]:
        if not isinstance(start, date) or not isinstance(end, date) or start > end:
            raise ValueError('Require inclusive chronological date window')
        if language not in {'E', 'C'} or not limits or list(limits) != sorted(set(limits)):
            raise ValueError('Require supported language and increasing page limits')
        if any(type(n) is not int or not 1 <= n <= 1000 for n in limits):
            raise ValueError('Page limit outside bounded public contract')
        code = stock_code(identity['code'])
        if not str(identity.get('stockId', '')).isdigit():
            raise ValueError('Missing exact search stock ID')
        out = Path(out); out.mkdir(parents=True, exist_ok=False)
        receipts = []
        def observed(response, name):
            path = out / name; path.write_bytes(response.content)
            receipts.append({'path': str(path), 'sha256': hashlib.sha256(response.content).hexdigest(),
                             'observed_at': datetime.now(timezone.utc).isoformat(), 'status': response.status_code})
        try:
            response = self._request('GET', SEARCH, params={
                'sortDir': '0', 'sortByRecordDate': 'on', 'searchType': '0', 'category': '0',
                't1code': '-2', 't2Gcode': '-2', 't2code': '-2', 'documentType': '-1',
                'rowRange': '0', 'lang': 'EN' if language == 'E' else 'ZH'})
            observed(response, 'search.html')
            view = re.search(r'javax\.faces\.ViewState.*?value="([^"]+)"', response.text)
            form = re.search(r'<form[^>]*action="([^"]+)"', response.text)
            if not view or not form:
                raise ValueError('Public JSF state/form missing')
            action = urljoin(BASE, html.unescape(form.group(1)))
            if urlparse(action).hostname != 'www1.hkexnews.hk':
                raise ValueError('Unexpected form-action host')
            response = self._request('POST', action, data={
                'j_idt10': 'j_idt10', 'j_idt10:loadMoreRange': '100',
                'javax.faces.ViewState': html.unescape(view.group(1)),
                'from': start.strftime('%Y%m%d'), 'to': end.strftime('%Y%m%d')})
            observed(response, 'posted.html')
            previous = None
            prior_total = None
            for limit in limits:
                response = self._request('GET', BASE + '/search/titleSearchServlet.do', params={
                    'sortDir': '0', 'sortByOptions': 'DateTime', 'category': '0', 'market': 'SEHK',
                    'stockId': str(identity['stockId']), 'documentType': '-1',
                    'fromDate': start.strftime('%Y%m%d'), 'toDate': end.strftime('%Y%m%d'),
                    'title': '', 'searchType': '0', 't1code': '-2', 't2Gcode': '-2', 't2code': '-2',
                    'rowRange': str(limit), 'lang': language}, headers={
                        'Accept': 'application/json', 'Referer': SEARCH, 'X-Requested-With': 'XMLHttpRequest'})
                observed(response, f'page_{limit}.json')
                rows, more, total = validate_page(response.json(), code=code, start=start, end=end,
                                                   language=language, previous=previous)
                if prior_total is not None and total != prior_total:
                    raise ValueError('Search count changed between cumulative pages')
                if len(rows) > limit:
                    raise ValueError('Server returned more than requested cumulative limit')
                previous, prior_total = rows, total
                if not more:
                    parsed = [parse_record(x, code=code, start=start, end=end, language=language) for x in rows]
                    (out / 'records.json').write_text(json.dumps(parsed, ensure_ascii=False, indent=2))
                    state = {'status': 'complete_current_search_window', 'code': code, 'language': language,
                             'start': start.isoformat(), 'end': end.isoformat(), 'records': len(rows),
                             'identity': identity, 'receipts': receipts, 'historical_vintage_certified': False,
                             'historical_revision_clocks_certified': False}
                    (out / 'manifest.json').write_text(json.dumps(state, indent=2))
                    return parsed
            raise ValueError('Bounded pagination incomplete; partition query before admission')
        except Exception as exc:
            (out / 'failure.json').write_text(json.dumps({'status': 'incomplete',
                'error_type': type(exc).__name__, 'reason': str(exc)[:300], 'receipts': receipts}, indent=2))
            raise
