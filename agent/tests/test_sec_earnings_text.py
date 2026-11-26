from pathlib import Path
from unittest.mock import Mock

import pytest

from backtest.loaders import sec_earnings_text as owner


REFERENCE = Path(__file__).resolve().parents[1] / 'research/us_earnings_8k_native_20261112_v1/runtime/reference'


def discover(body):
    return owner.discover_exhibit(body, cik='320193', accession='0000320193-23-000005',
                                  known_at='2023-02-02T22:30:33Z')


@pytest.fixture
def header():
    return (REFERENCE / 'apple_20230202_index_headers.html').read_bytes()


def test_real_original_issuer_clock_and_exact_exhibit(header):
    event = discover(header)
    assert event['acceptance_utc'] == '2023-02-02T21:30:33+00:00'
    assert event['exhibit_url'].endswith('/a8-kex991q1202312312022.htm')
    assert not event['historical_first_seen_certified']


@pytest.mark.parametrize('replacement', [
    (b'CENTRAL INDEX KEY:\t\t\t0000320193', b'CENTRAL INDEX KEY:\t\t\t0000000001'),
    (b'CONFORMED SUBMISSION TYPE:\t8-K', b'CONFORMED SUBMISSION TYPE:\t8-K/A'),
    (b'<ITEMS>2.02', b'<ITEMS>9.01'),
    (b'&lt;FILENAME&gt;a8-kex991q1202312312022.htm', b'&lt;FILENAME&gt;../../other.htm'),
])
def test_no_identity_form_item_or_path_substitution(header, replacement):
    old, new = replacement
    assert old in header, 'fixture mutation must exercise its named risk'
    with pytest.raises(ValueError):
        discover(header.replace(old, new))


def test_future_clock_and_multiple_exhibits_reject(header):
    with pytest.raises(ValueError, match='clock|mismatch'):
        owner.discover_exhibit(header, cik='320193', accession='0000320193-23-000005',
                               known_at='2023-02-02T21:30:33Z')
    duplicate = b'&lt;DOCUMENT&gt;\n&lt;TYPE&gt;EX-99.1\n&lt;FILENAME&gt;second.htm\n&lt;/DOCUMENT&gt;'
    with pytest.raises(ValueError, match='EX-99.1'):
        discover(header.replace(b'</BODY>', duplicate + b'</BODY>'))


def test_numeric_tables_nested_narrative_boilerplate_and_dedup():
    html = b'''<div><p>The company delivered strong demand this quarter.</p>
    <p>The company delivered strong demand this quarter.</p>
    <table><tr><td>Revenue</td><td>100</td></tr><tr><td>Cost</td><td>40</td></tr>
    <tr><td>Profit</td><td>60</td></tr></table>
    <p>Operating demand weakened across several important business units.</p>
    <h2>Forward-looking statements</h2><p>Everything will be amazing forever after this date.</p></div>'''
    result = owner.extract_narrative(html)
    assert result['removed_financial_tables'] == 1
    assert len(result['sentences']) == 2
    assert all('forever' not in x and '100' not in x for x in result['sentences'])
    assert result['ended_at'] == 'Forward-looking statements'


def test_real_exhibit_is_narrative_not_forecast_or_financial_tables():
    result = owner.extract_narrative((REFERENCE / 'apple_20230202_ex991.html').read_bytes())
    assert result['unknown_reason'] is None
    assert 3 <= len(result['sentences']) <= 64
    assert result['removed_financial_tables'] >= 1
    assert result['ended_at']


def test_bounded_response_and_denial_retained_without_retry(monkeypatch):
    response = Mock(url='https://www.sec.gov/Archives/edgar/data/1/000000000123000001/a.htm',
                    status_code=403, headers={'Content-Type': 'text/html'})
    response.iter_content.return_value = [b'blocked', b'0123456789']
    get = Mock(return_value=response)
    monkeypatch.setattr(owner, 'throttled_get', get)
    monkeypatch.setattr(owner, '_user_agent', lambda: 'unchanged-test-identity')
    result = owner.capture_text(response.url, maximum_bytes=10)
    assert result.status_code == 403 and result.body == b'blocked012' and not result.complete
    get.assert_called_once()
    assert get.call_args.kwargs['min_interval'] >= 1
    response.close.assert_called_once()


def test_plain_text_unknown_and_unsupported_url():
    assert owner.extract_narrative(b'123 456', plain_text=True)['unknown_reason']
    with pytest.raises(ValueError):
        owner.capture_text('https://example.com/a.htm', maximum_bytes=10)
