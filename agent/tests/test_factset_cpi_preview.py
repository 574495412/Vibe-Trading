"""Source/clock validation only; fixtures do not establish strategy performance."""
import hashlib
import json

import pandas as pd
import pytest

from backtest.loaders.factset_cpi_preview import parse_factset_cpi_preview
from backtest.loaders.macro_surprises import FORECAST_FIELDS, RELEASE_FIELDS, admit_macro_surprises

URL = 'https://insight.factset.com/consumer-price-index-cpi-for-january-2024-is-projected-to-rise-2.9-year-over-year'
TITLE = 'Consumer Price Index (CPI) for January 2024 is Projected to Rise 2.9% Year-Over-Year'
HEADLINE = ('The median estimate (year-over-year, not seasonally adjusted) for the consumer '
            'price index (CPI) for the month of January 2024 is 2.9%.')
CORE = ('The median estimate (year-over-year, not seasonally adjusted) for the consumer '
        'price index excluding food &amp; energy (Core CPI) is 3.7%.')
COLLECTION = 'The median estimate of 2.9% is based on 9 estimates collected by FactSet.'
RELEASE = ('The U.S. Bureau of Labor Statistics (BLS) will release the CPI and Core CPI '
           'numbers for January tomorrow (February 13).')


def fixture(**changes):
    schema = dict(**{'@type': 'BlogPosting'}, mainEntityOfPage={'@id': URL},
                  headline=TITLE, datePublished='2024-02-12', dateModified='2024-02-12')
    schema.update(changes.pop('schema', {}))
    values = dict(url=URL, schema=json.dumps(schema), title=TITLE,
                  byline='By John Butters | February 12, 2024',
                  text=''.join(f'<p>{p}</p>' for p in [HEADLINE, COLLECTION, CORE, RELEASE]))
    values.update(changes)
    return ('''<html><head><link rel="canonical" href="{url}">
    <script type="application/ld+json">{schema}</script></head><body>
    <h1>{title}</h1><div class="fs--blog--single--meta">{byline}</div>
    <span id="hs_cos_wrapper_post_body">{text}</span></body></html>'''.format(**values)).encode()


def parse(body=None, url=URL, **kwargs):
    body = fixture() if body is None else body
    return parse_factset_cpi_preview(body, url, hashlib.sha256(body).hexdigest(), **kwargs)


def test_exact_two_medians_and_conservative_date_bound_not_retrieval_time():
    result = parse()
    rows = result['forecasts']
    assert [r['value'] for r in rows] == [2.9, 3.7]
    assert all(r['published_at'] == '2024-02-13T05:00:00+00:00' for r in rows)
    assert all(r['available_at'] == '2024-02-13T06:00:00+00:00' for r in rows)
    assert result['headline_estimate_count'] == 9 and result['core_estimate_count'] is None
    assert not result['historical_first_seen_certified']
    assert not result['original_historical_bytes_certified']
    assert result['declared_release_date'] == '2024-02-13'


@pytest.mark.parametrize('change', [
    {'url': URL.replace('insight.factset.com', 'other.example')},
    {'schema': {'mainEntityOfPage': {'@id': URL + '-other'}}},
    {'schema': {'headline': TITLE + ' edited'}},
    {'schema': {'datePublished': '2024-02-11'}},
    {'schema': {'datePublished': '2024-02-12 12:00:00'}},
    {'schema': {'dateModified': '2024-02-13'}},
    {'schema': {'dateModified': '2024-02-13T08:30:00-05:00'}},
    {'schema': {'dateModified': '2024-02-11'}},
    {'byline': 'By Unknown | February 12, 2024'},
    {'text': HEADLINE + CORE + RELEASE},
    {'text': HEADLINE.replace('median', 'mean') + CORE + COLLECTION + RELEASE},
    {'text': HEADLINE.replace('not seasonally adjusted', 'seasonally adjusted') + CORE + COLLECTION + RELEASE},
    {'text': HEADLINE.replace('January 2024', 'January 2023') + CORE + COLLECTION + RELEASE},
    {'text': HEADLINE + CORE.replace('year-over-year', 'month-over-month') + COLLECTION + RELEASE},
    {'text': HEADLINE + CORE + COLLECTION + RELEASE.replace('February 13', 'February 14')},
    {'text': HEADLINE + HEADLINE + CORE + COLLECTION + RELEASE},
])
def test_incompatible_identity_statistic_measurement_or_revision_is_rejected(change):
    with pytest.raises(ValueError):
        parse(fixture(**change))


def test_hidden_or_retrospective_text_cannot_supply_or_duplicate_forecast():
    result = parse(fixture(text=(f'<div hidden>{HEADLINE}</div>'
        '<p>Last month the actual CPI was 99.9%, compared with a median estimate of 98.9%.</p>'
        + HEADLINE + CORE + COLLECTION + RELEASE)))
    assert result['forecasts'][0]['value'] == 2.9
    with pytest.raises(ValueError):
        parse(fixture(text=f'<div hidden>{HEADLINE}</div>' + CORE + COLLECTION + RELEASE))


def test_hash_source_host_and_latency_contracts():
    body = fixture()
    with pytest.raises(ValueError):
        parse_factset_cpi_preview(body, URL, '0' * 64)
    for url in [URL + '?a=1', URL.replace('https:', 'http:'), URL.replace('factset.com', 'factset.com.evil.test')]:
        with pytest.raises(ValueError):
            parse(body, url)
    for delay in [True, -1, float('inf'), '1']:
        with pytest.raises(ValueError):
            parse(latency_hours=delay)


def test_native_initial_release_pairing_clock_boundaries_and_future_prefix():
    forecasts = pd.DataFrame(parse()['forecasts'], columns=FORECAST_FIELDS)
    actuals = pd.DataFrame([dict(release_id=f'{s}:2024-01', series_id=s,
        reference_period='2024-01', unit='percent', transformation='YoY',
        seasonal_adjustment='NSA', value=value, version_id='original', release_stage='initial',
        published_at='2024-02-13T13:30:00Z', available_at='2024-02-13T14:30:00Z',
        source_url='https://www.bls.gov/news.release/archives/cpi_02132024.htm',
        content_sha256='a' * 64) for s, value in [('CPI_YOY', 3.1), ('CORE_CPI_YOY', 3.9)]],
        columns=RELEASE_FIELDS)
    args = dict(forecast_source_id='FactSet', forecast_statistic='median')
    admit = lambda data, asof: admit_macro_surprises(actuals, data, as_of=asof, **args)
    assert admit(forecasts, '2024-02-13T14:29:59Z').empty
    original = admit(forecasts, '2024-02-13T14:30:00Z')
    assert original.surprise_known.all() and original.surprise.tolist() == pytest.approx([.2, .2])
    future = forecasts.copy()
    future['version_id'] = 'future'
    future['value'] = -999
    future['published_at'] = future['available_at'] = '2024-02-14T06:00:00Z'
    pd.testing.assert_frame_equal(original, admit(pd.concat([forecasts, future]), '2024-02-13T14:30:00Z'))
    late = forecasts.copy()
    late['available_at'] = '2024-02-13T13:30:00Z'
    assert not admit(late, '2024-02-13T14:30:00Z').surprise_known.any()


def test_date_bound_tracks_dst_and_missing_revision_is_not_certified():
    source = fixture().replace(b'January 2024', b'February 2024').replace(
        b'january-2024', b'february-2024').replace(b'2024-02-12', b'2024-03-11').replace(
        b'February 12, 2024', b'March 11, 2024').replace(
        b'January tomorrow (February 13)', b'February tomorrow (March 12)')
    result = parse(source, URL.replace('january-2024', 'february-2024'))
    assert result['forecasts'][0]['available_at'] == '2024-03-12T05:00:00+00:00'
    missing = parse(fixture(schema={'dateModified': None}))
    assert missing['revision_bound'] is None
    assert not missing['complete_revision_history_certified']


def test_opt_in_known_title_url_and_release_variants_preserve_exact_values():
    variant_url = URL.replace('-year-over-year', '-y/y')
    variant_title = TITLE.replace('for January', 'For January').replace('is Projected', 'Is Projected').replace('Year-Over-Year', '(Y/Y)')
    schema = dict(**{'@type': 'BlogPosting'}, mainEntityOfPage={'@id': variant_url},
                  headline=variant_title, datePublished='2024-02-12', dateModified='2024-02-12')
    release = ('Tomorrow (February 13) the U.S. Bureau of Labor Statistics (BLS) '
               'will release the CPI and Core CPI numbers for January.')
    body = fixture(url=variant_url, title=variant_title, schema=schema,
                   text=HEADLINE + CORE + COLLECTION + release)
    with pytest.raises(ValueError):
        parse(body, variant_url)
    result = parse(body, variant_url, source_layout='publisher_variants_v1')
    original = parse()
    for new, old in zip(result['forecasts'], original['forecasts']):
        for field in ['series_id', 'reference_period', 'unit', 'transformation',
                      'seasonal_adjustment', 'value', 'published_at', 'available_at',
                      'forecast_source_id', 'forecast_statistic']:
            assert new[field] == old[field]
    assert parse(source_layout='publisher_variants_v1') == original
    with pytest.raises(ValueError):
        parse(source_layout='anything')


def test_opt_in_canonical_primary_article_and_equivalent_title_do_not_change_measurement():
    variant_title = TITLE.replace('for January', 'For January').replace('is Projected', 'Is Projected').replace('Year-Over-Year', '(Y/Y)')
    body = fixture(title=variant_title, schema={'@type': 'Article'})
    for layout in ['original', 'publisher_variants_v1']:
        with pytest.raises(ValueError):
            parse(body, source_layout=layout)
    result = parse(body, source_layout='publisher_variants_v2')
    assert result['forecasts'][0]['value'] == 2.9
    assert result['forecasts'][1]['value'] == 3.7
    assert result['forecasts'][0]['available_at'] == '2024-02-13T06:00:00+00:00'
    with pytest.raises(ValueError):
        parse(fixture(schema={'@type': 'Article', 'mainEntityOfPage': 'True'}),
              source_layout='publisher_variants_v2')
    with pytest.raises(ValueError):
        parse(fixture(text=HEADLINE + CORE + RELEASE), source_layout='publisher_variants_v2')
