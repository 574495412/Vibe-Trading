"""Input-contract tests using synthetic metadata; no network or account mocks."""
from copy import deepcopy
from datetime import date
import json

import pytest

from backtest.loaders.hkex_filings import parse_identity, parse_record, stock_code, validate_page


def record(news='100', code='00700<br/>80700', stamp='18/03/2026 16:30', total='1'):
    return {'NEWS_ID': news, 'STOCK_CODE': code, 'DATE_TIME': stamp, 'TOTAL_COUNT': total,
            'TITLE': 'Results', 'LONG_TEXT': 'Final Results [Cancelled]',
            'FILE_LINK': '/listedco/listconews/sehk/2026/0318/2026031800388.pdf'}


def page(rows=None, total=1, more=False):
    rows = [record()] if rows is None else rows
    return {'result': json.dumps(rows), 'recordCnt': total, 'loadedRecord': len(rows),
            'hasNextRow': more, 'lang': 'E'}


def parse(data, **kwargs):
    return validate_page(data, code='00700', start=date(2026, 3, 1), end=date(2026, 3, 31),
                         language='E', **kwargs)


def test_numeric_format_is_not_alias_inference():
    assert stock_code('0700.HK') == '00700'
    assert stock_code('00700') == '00700'
    for invalid in ['700.HK', '0700.US', 'Tencent', '700', '00700.HK']:
        with pytest.raises(ValueError):
            stock_code(invalid)


def test_exact_identity_no_fuzzy_or_duplicate_match():
    rows = [{'code': '00700', 'stockId': 7609}, {'code': '80700', 'stockId': 7609}]
    assert parse_identity('callback(' + json.dumps({'stockInfo': rows}) + ');', '0700.HK') == rows[0]
    for text in ['<html>denied</html>', 'callback({"stockInfo": []})',
                 'callback(' + json.dumps({'stockInfo': rows + rows}) + ')']:
        with pytest.raises(ValueError):
            parse_identity(text, '00700')


def test_exact_timezone_and_current_cancellation_is_not_historical_clock():
    result = parse_record(record(), code='00700', start=date(2026, 3, 1), end=date(2026, 3, 31), language='E')
    assert result['release_utc'] == '2026-03-18T08:30:00+00:00'
    assert result['release_hk'] == '2026-03-18T16:30:00+08:00'
    assert 'Cancelled' in result['classification']
    assert result['historical_revision_clock'] is None
    assert result['historical_vintage_certified'] is False


@pytest.mark.parametrize('changed', [
    {'STOCK_CODE': '00701'}, {'DATE_TIME': '18/03/2026'}, {'DATE_TIME': '03/18/2026 16:30'},
    {'DATE_TIME': '01/04/2026 09:00'}, {'NEWS_ID': ''},
    {'FILE_LINK': 'https://example.com/listedco/listconews/a.pdf'},
    {'FILE_LINK': '/other/a.pdf'}, {'TOTAL_COUNT': '2'},
])
def test_bad_row_rejected(changed):
    row = record(); row.update(changed)
    with pytest.raises(ValueError):
        parse(page([row]))


@pytest.mark.parametrize('changes', [
    {'hasNextRow': None}, {'hasNextRow': 'false'}, {'hasNextRow': True},
    {'recordCnt': 0}, {'loadedRecord': 2}, {'recordCnt': None}, {'lang': 'C'},
    {'result': 'not-json'}, {'result': '{}'},
])
def test_bad_envelope_rejected(changes):
    data = page(); data.update(changes)
    with pytest.raises((ValueError, json.JSONDecodeError)):
        parse(data)


def test_empty_window_requires_explicit_terminal_and_zero_counts():
    assert parse(page([], total=0)) == ([], False, 0)
    value = page([], total=0); value['result'] = 'null'
    assert parse(value) == ([], False, 0)
    with pytest.raises(ValueError):
        parse(page([], total=1, more=False))


def test_cumulative_pages_preserve_full_rows_and_identity():
    first, second = record('1', total='2'), record('2', total='2')
    assert parse(page([first], total=2, more=True)) == ([first], True, 2)
    assert parse(page([first, second], total=2), previous=[first]) == ([first, second], False, 2)
    with pytest.raises(ValueError):
        parse(page([second, first], total=2), previous=[first])
    revised = deepcopy(first); revised['TITLE'] = 'Altered'
    with pytest.raises(ValueError):
        parse(page([revised, second], total=2), previous=[first])
    with pytest.raises(ValueError):
        parse(page([first, first], total=2))
    with pytest.raises(ValueError):
        parse(page([first], total=2, more=True), previous=[first])


def test_same_minute_different_announcements_are_preserved():
    first, second = record('1', total='2'), record('2', total='2')
    rows, more, _ = parse(page([first, second], total=2))
    assert len(rows) == 2 and not more
