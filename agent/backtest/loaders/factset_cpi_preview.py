"""Original FactSet CPI-preview medians for the native macro input contract.

Local extension, not a historical delivery or original-byte certification.
Date-only articles use a conservative New York end-of-day publication bound.
No trade direction, score, return or missing-forecast imputation is produced.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd

from backtest.loaders.issuer_policy_news import _text


def _date(text):
    if not isinstance(text, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        raise ValueError('Explicit calendar publication/revision date required')
    return datetime.strptime(text, '%Y-%m-%d').date()


def _upper_bound(text):
    if isinstance(text, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        day = _date(text)
        # Next local midnight is an upper bound, including either DST offset.
        bound = pd.Timestamp(day + timedelta(days=1), tz='America/New_York')
        return day, bound.tz_convert('UTC'), 'date_only_NY_next_midnight_upper_bound'
    try:
        clock = pd.Timestamp(text)
    except (TypeError, ValueError):
        raise ValueError('Explicit publication/revision clock required') from None
    if clock is pd.NaT or clock.tzinfo is None:
        raise ValueError('Exact publication/revision clock needs timezone')
    return clock.tz_convert('America/New_York').date(), clock.tz_convert('UTC'), 'explicit_offset'


def parse_factset_cpi_preview(body, source_url, content_sha256, *, latency_hours=1,
                              source_layout='original'):
    """Extract two exact headline/core medians and their source evidence.

    The source must state median/YoY/NSA, the headline reference month, FactSet
    survey collection and tomorrow's BLS release date. Other body paragraphs,
    including retrospective actuals and author biographies, cannot supply a
    forecast. Canonical URL, structured headline, visible byline date and
    current revision must agree. Missing revision history remains uncertified.

    ``published_at`` is explicitly a conservative modeled upper bound when
    only a date is known. Retrieval timestamps are never used. Native
    ``admit_macro_surprises`` still owns initial-release pairing/availability.
    """
    if source_layout not in {'original', 'publisher_variants_v1', 'publisher_variants_v2'}:
        raise ValueError('Explicit supported publisher layout required')
    url = urlsplit(source_url)
    if (url.scheme != 'https' or url.netloc != 'insight.factset.com'
            or url.query or url.fragment or not url.path.startswith('/consumer-price-index-cpi-for-')):
        raise ValueError('Original canonical FactSet CPI preview URL required')
    if (not isinstance(body, bytes) or not body or len(body) > 2 * 1024 * 1024
            or not isinstance(content_sha256, str)
            or not re.fullmatch('[0-9a-f]{64}', content_sha256)
            or hashlib.sha256(body).hexdigest() != content_sha256):
        raise ValueError('Exact bounded source bytes and SHA256 required')
    if (isinstance(latency_hours, (bool, np.bool_))
            or not isinstance(latency_hours, (int, float))
            or not np.isfinite(latency_hours) or latency_hours < 0):
        raise ValueError('Finite nonnegative processing delay required')
    soup = BeautifulSoup(body.decode('utf-8', errors='strict'), 'html.parser')
    canonical = soup.select('link[rel="canonical"]')
    if len(canonical) != 1 or canonical[0].get('href') != source_url:
        raise ValueError('Canonical publisher URL mismatch')
    schemas = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(script.get_text())
        except (TypeError, ValueError):
            raise ValueError('Valid structured source identity required') from None
        if isinstance(value, dict):
            if value.get('@type') == 'BlogPosting':
                schemas.append(value)
            elif (source_layout == 'publisher_variants_v2' and value.get('@type') == 'Article'
                    and isinstance(value.get('mainEntityOfPage'), dict)
                    and value['mainEntityOfPage'].get('@id') == source_url):
                schemas.append(value)
    if len(schemas) != 1:
        raise ValueError('One original BlogPosting identity required')
    schema = schemas[0]
    entity = schema.get('mainEntityOfPage')
    if not isinstance(entity, dict) or entity.get('@id') != source_url:
        raise ValueError('Structured source URL mismatch')
    headings = soup.select('h1')
    bylines = soup.select('.fs--blog--single--meta')
    bodies = soup.select('#hs_cos_wrapper_post_body')
    if len(headings) != 1 or len(bylines) != 1 or len(bodies) != 1:
        raise ValueError('One visible headline, byline and original body required')
    visible = lambda node: _text(str(node).encode('utf-8'))
    title = visible(headings[0])
    structured_title = schema.get('headline')
    if source_layout == 'publisher_variants_v2' and isinstance(structured_title, str):
        equal_titles = (title.casefold().replace('(y/y)', 'year-over-year')
                        == structured_title.casefold().replace('(y/y)', 'year-over-year'))
    else:
        equal_titles = title == structured_title
    if not equal_titles:
        raise ValueError('Structured and visible headline mismatch')
    day, publication_bound, precision = _upper_bound(schema.get('datePublished'))
    byline = visible(bylines[0])
    date_text = re.findall(r'[A-Z][a-z]+ \d{1,2}, \d{4}', byline)
    if (len(date_text) != 1 or datetime.strptime(date_text[0], '%B %d, %Y').date() != day
            or 'John Butters' not in byline):
        raise ValueError('Visible source author/publication date mismatch')
    modified = schema.get('dateModified')
    revision_bound = None
    revision_precision = None
    if modified is not None:
        _, revision_bound, revision_precision = _upper_bound(modified)
        if revision_bound < publication_bound:
            raise ValueError('Revision cannot precede publication')
    text = visible(bodies[0])
    metric = r'The median estimate \(year-over-year, not seasonally adjusted\) for the consumer price index'
    headline = re.findall(metric + r' \(CPI\) for the month of ([A-Z][a-z]+ \d{4}) is (-?\d+(?:\.\d+)?)%\.', text)
    core = re.findall(metric + r' excluding food & energy \(Core CPI\) is (-?\d+(?:\.\d+)?)%\.', text)
    if len(headline) != 1 or len(core) != 1:
        raise ValueError('Exactly one headline/core median with YoY NSA identity required')
    period = pd.Period(datetime.strptime(headline[0][0], '%B %Y'), freq='M')
    expected_title = (f'Consumer Price Index (CPI) for {headline[0][0]} is Projected '
                      f'to Rise {headline[0][1]}% Year-Over-Year')
    titles = {expected_title}
    if source_layout != 'original':
        titles.add(expected_title.replace('Year-Over-Year', '(Y/Y)'))
        title_matches = title.casefold() in {t.casefold() for t in titles}
    else:
        title_matches = title == expected_title
    if not title_matches or period.end_time.date() >= day:
        raise ValueError('Forecast reference period/headline mismatch')
    expected_path = ('/consumer-price-index-cpi-for-' + period.strftime('%B-%Y').lower()
                     + '-is-projected-to-rise-' + headline[0][1] + '-year-over-year')
    paths = {expected_path}
    if source_layout != 'original':
        paths.add(expected_path.replace('-year-over-year', '-y/y'))
    if url.path not in paths or not np.isfinite([float(headline[0][1]), float(core[0])]).all():
        raise ValueError('Exact source path and finite forecast values required')
    collection = re.findall(r'The median estimate of (-?\d+(?:\.\d+)?)% is based on (\d+) estimates collected by FactSet\.', text)
    if (len(collection) != 1 or float(collection[0][0]) != float(headline[0][1])
            or int(collection[0][1]) < 1):
        raise ValueError('Explicit FactSet median survey collection required')
    release_day = day + timedelta(days=1)
    release_statement = (f'The U.S. Bureau of Labor Statistics (BLS) will release the CPI and '
                         f'Core CPI numbers for {period.strftime("%B")} tomorrow '
                         f'({release_day.strftime("%B")} {release_day.day}).')
    release_statements = [release_statement]
    if source_layout != 'original':
        release_statements.append(
            f'Tomorrow ({release_day.strftime("%B")} {release_day.day}) the U.S. Bureau '
            f'of Labor Statistics (BLS) will release the CPI and Core CPI numbers '
            f'for {period.strftime("%B")}.')
    if sum(text.count(statement) for statement in release_statements) != 1:
        raise ValueError('Explicit next-day original BLS release identity required')
    release_clock = pd.Timestamp(str(release_day) + ' 08:30:00', tz='America/New_York').tz_convert('UTC')
    # No post-release edited article can supply a pre-release forecast version.
    if publication_bound >= release_clock or (revision_bound is not None and revision_bound >= release_clock):
        raise ValueError('Source publication/revision is not before initial release')
    source_bound = max(publication_bound, revision_bound) if revision_bound is not None else publication_bound
    available = source_bound + pd.Timedelta(hours=latency_hours)
    rows = []
    for series, value in [('CPI_YOY', headline[0][1]), ('CORE_CPI_YOY', core[0])]:
        rows.append(dict(release_id=f'{series}:{period}', series_id=series,
            reference_period=str(period), unit='percent', transformation='YoY',
            seasonal_adjustment='NSA', value=float(value),
            version_id='article_sha256:' + content_sha256,
            published_at=publication_bound.isoformat(), available_at=available.isoformat(),
            source_url=source_url, content_sha256=content_sha256,
            forecast_source_id='FactSet', forecast_statistic='median'))
    return dict(forecasts=rows, publication_date=str(day),
        publication_clock_precision=precision, revision_clock_precision=revision_precision,
        revision_bound=None if revision_bound is None else revision_bound.isoformat(),
        declared_release_date=str(release_day), release_clock=release_clock.isoformat(),
        headline_estimate_count=int(collection[0][1]), core_estimate_count=None,
        historical_first_seen_certified=False, original_historical_bytes_certified=False,
        complete_revision_history_certified=False, continuous_consensus_coverage=False,
        clock_is_modeled_bound=precision != 'explicit_offset')
