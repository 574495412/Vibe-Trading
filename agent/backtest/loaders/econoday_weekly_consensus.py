"""Local source parser for public Econoday weekly US CPI forecast candidates.

This is not an authenticated historical feed. A printed date gives a modeled
upper-bound publication clock, not first-seen proof. Missing adjustment metadata
is explicitly UNKNOWN; callers must not relabel it NSA to create surprises.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
import pandas as pd


MONTHS = {name: number for number, name in enumerate([
    'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'], 1)}
WEEKDAYS = dict(Mon=0, Tue=1, Wed=2, Thu=3, Fri=4, Sat=5, Sun=6)


def _normalize(value):
    return re.sub(r'\s+', ' ', value).strip()


def parse_weekly_cpi_candidates(body: bytes, *, source_url: str) -> dict:
    """Extract only explicitly labeled future YoY consensus, never actual review."""
    parsed = urlsplit(source_url)
    query = parse_qs(parsed.query)
    if (parsed.scheme != 'https' or parsed.netloc != 'fidelity.econoday.com'
            or parsed.path != '/byshoweventarticle' or len(query.get('fid', [])) != 1
            or not query['fid'][0].isdigit()):
        raise ValueError('Exact observed public Econoday article identity required')
    if not body or len(body) > 2 * 1024 * 1024:
        raise ValueError('Complete bounded article bytes required')
    soup = BeautifulSoup(body.decode('utf-8', errors='strict'), 'html.parser')
    full_text = _normalize(soup.get_text(' ', strip=True))
    dates = re.findall(r'Global Economics\s*-\s*([A-Z][a-z]+ \d{1,2}, \d{4})', full_text)
    if len(dates) != 1 or 'Consensus Data Sources: Econoday Consensus Survey' not in full_text:
        raise ValueError('One printed publication date and named consensus survey required')
    publication_day = pd.Timestamp(dates[0])
    # Latest possible printed-day publication under an explicitly modeled US
    # Eastern local-day convention. The source supplies no exact release hour.
    publication_upper_bound = (publication_day + pd.Timedelta(days=1)).tz_localize('America/New_York').tz_convert('UTC')
    available = publication_upper_bound + pd.Timedelta(hours=1)
    paragraphs = [_normalize(p.get_text(' ', strip=True)) for p in soup.find_all('p')]
    ahead = [(i, text) for i, text in enumerate(paragraphs) if text.startswith('Looking Ahead: Week of ')]
    if len(ahead) != 1:
        raise ValueError('One forward-looking weekly section required')
    ahead_index, heading = ahead[0]
    match = re.fullmatch(r'Looking Ahead: Week of ([A-Z][a-z]+) (\d{1,2}) to (?:([A-Z][a-z]+) )?(\d{1,2}) \(all days local\)', heading)
    if not match or match[1] not in MONTHS or (match[3] and match[3] not in MONTHS):
        raise ValueError('Unsupported explicit weekly date schema')
    start_month = MONTHS[match[1]]
    end_month = MONTHS[match[3]] if match[3] else start_month
    start_year = publication_day.year + (start_month < publication_day.month)
    start = pd.Timestamp(year=start_year, month=start_month, day=int(match[2]))
    end = pd.Timestamp(year=start_year + (end_month < start_month), month=end_month, day=int(match[4]))
    if not 0 <= (start-publication_day).days <= 10 or not 0 <= (end-start).days <= 6:
        raise ValueError('Forward-looking week must follow the printed publication day')
    consensus = [i for i in range(ahead_index+1, len(paragraphs)) if paragraphs[i] == 'The Consensus']
    if len(consensus) != 1:
        raise ValueError('One explicit future consensus block required')
    candidates = []
    digest = hashlib.sha256(body).hexdigest()
    starts = [i for i in range(consensus[0]+1, len(paragraphs)) if paragraphs[i].startswith('US CPI for ')]
    for index in starts:
        header = re.fullmatch(r'US CPI for ([A-Z][a-z]+) \((Mon|Tue|Wed|Thu|Fri) (\d{4}) GMT; .*\)', paragraphs[index])
        if not header or header[1] not in MONTHS:
            raise ValueError('Unsupported exact US CPI release identity/clock')
        days = pd.date_range(start, end)
        day, = [d for d in days if d.weekday() == WEEKDAYS[header[2]]]
        release_at = day.tz_localize('UTC') + pd.Timedelta(hours=int(header[3][:2]), minutes=int(header[3][2:]))
        if available >= release_at:
            raise ValueError('Modeled source availability is not strictly pre-release')
        month = MONTHS[header[1]]
        reference_year = day.year - (month > day.month)
        reference = f'{reference_year:04d}-{month:02d}'
        series = 'CPI_YOY'
        seen = set()
        for text in paragraphs[index+1:]:
            if text == 'US CPI Core, Less Food & Energy':
                series = 'CORE_CPI_YOY'
                continue
            # Explicit foreign/other-event headings terminate this release.
            if re.match(r'^[A-Z].*\((?:Mon|Tue|Wed|Thu|Fri)\b', text):
                break
            value = re.fullmatch(r'Consensus Forecast\s*,\s*Year over Year\s*:\s*([+-]?\d+(?:\.\d+)?)%', text)
            if value:
                if series in seen:
                    raise ValueError('Duplicate future consensus measurement')
                seen.add(series)
                candidates.append(dict(
                    release_id=series+':'+reference, series_id=series, reference_period=reference,
                    unit='percent', transformation='YoY', seasonal_adjustment='UNKNOWN',
                    value=float(value[1]), version_id='econoday-fid'+query['fid'][0]+':'+digest,
                    published_at=publication_upper_bound.isoformat(), available_at=available.isoformat(),
                    source_url=source_url, content_sha256=digest,
                    expected_actual_publication=release_at.isoformat(), forecast_source_id='econoday_consensus',
                    forecast_statistic=None, raw_label=text,
                    publication_clock_modeled=True, historical_first_seen_certified=False,
                    adjustment_evidence='not stated in the weekly source;do not infer NSA'))
        if seen != {'CPI_YOY', 'CORE_CPI_YOY'}:
            raise ValueError('Both distinct US headline/core annual measurements required')
    if len({c['release_id'] for c in candidates}) != len(candidates):
        raise ValueError('Duplicate candidate release identities')
    return dict(printed_publication_day=publication_day.date().isoformat(),
                week_start=start.date().isoformat(), week_end=end.date().isoformat(),
                candidates=candidates, historical_first_seen_certified=False,
                unknown_fields=['forecast_statistic', 'seasonal_adjustment'])
