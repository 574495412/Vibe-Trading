"""Original MUFG weekly calendar inputs, without inferring a survey median.

Current publisher bytes and visible date bounds do not certify historical byte
vintages, first delivery, contributor identity or revision history. Mapping an
exact USD CPI YoY row to BLS headline percent/YoY/NSA is an explicit local
measurement convention, not text literally present in every source table.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd


def _text(node):
    return ' '.join(node.get_text(' ', strip=True).split())


def _date(text):
    for fmt in ('%b %d, %Y', '%B %d, %Y'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError('One explicit visible publication date required')


def _table_dates(cells, publication):
    candidates=[]
    for fmt in ('%d/%m/%Y', '%m/%d/%Y'):
        try:
            dates=[datetime.strptime(value, fmt).date() for value in cells]
        except ValueError:
            continue
        if all(0 <= (day-publication).days <= 12 for day in dates):
            candidates.append(dates)
    if not candidates or any(value != candidates[0] for value in candidates[1:]):
        raise ValueError('Unambiguous complete weekly calendar date orientation required')
    return candidates[0]


def parse_mufg_weekly_cpi(body, source_url, content_sha256, *, reference_period,
                          release_at, latency_hours=1):
    """Bind one exact original-release calendar row without reading actual values.

    Missing forecasts remain unknown. The expected BLS reference/instant are
    binding inputs, not a way to pick favorable alternative values or clocks.
    Rows for core CPI, other currencies, MoM, previous values and retrospective
    prose cannot supply headline forecasts. ``consensus_unspecified`` requires
    explicit opt-in in the owning native macro-surprise lifecycle.
    """
    source=urlsplit(source_url)
    match=re.fullmatch(r'/fx/fx-weekly-(\d{1,2})-([a-z]+)-(20\d{2})/',source.path)
    if (source.scheme!='https' or source.netloc!='www.mufgresearch.com'
            or source.query or source.fragment or not match):
        raise ValueError('Original non-template MUFG FX Weekly URL required')
    if (not isinstance(body,bytes) or not body or len(body)>2*1024**2
            or not isinstance(content_sha256,str) or not re.fullmatch('[0-9a-f]{64}',content_sha256)
            or hashlib.sha256(body).hexdigest()!=content_sha256):
        raise ValueError('Bounded exact source bytes and SHA256 required')
    if (isinstance(latency_hours,(bool,np.bool_)) or not isinstance(latency_hours,(int,float))
            or not np.isfinite(latency_hours) or latency_hours<0):
        raise ValueError('Finite nonnegative processing delay required')
    if not isinstance(reference_period,str) or not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])',reference_period):
        raise ValueError('Explicit monthly reference required')
    release=pd.Timestamp(release_at)
    if release is pd.NaT or release.tzinfo is None:
        raise ValueError('Explicit original release instant required')
    release=release.tz_convert('UTC')
    publication=datetime.strptime(' '.join(match.groups()),'%d %B %Y').date()
    soup=BeautifulSoup(body.decode('utf-8',errors='strict'),'html.parser')
    headings=soup.select('h1');details=soup.select('.publication-header__details')
    if len(headings)!=1 or _text(headings[0])!='FX Weekly' or len(details)!=1:
        raise ValueError('One original FX Weekly heading and byline required')
    byline_dates=[]
    for entry in details[0].select('li'):
        try:byline_dates.append(_date(_text(entry)))
        except ValueError:pass
    if byline_dates!=[publication]:
        raise ValueError('Source slug and visible publication date disagree')
    canonical=soup.select('link[rel=canonical]')
    if canonical and (len(canonical)!=1 or canonical[0].get('href')!=source_url):
        raise ValueError('Canonical source identity mismatch')
    bound=pd.Timestamp(publication+timedelta(days=1),tz='Europe/London').tz_convert('UTC')
    revision_clocks=[]
    for meta in soup.select('meta[property="article:modified_time"],meta[name="dateModified"]'):
        value=meta.get('content')
        if isinstance(value,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
            revision=pd.Timestamp(datetime.strptime(value,'%Y-%m-%d').date()+timedelta(days=1),tz='Europe/London').tz_convert('UTC')
        else:
            revision=pd.Timestamp(value)
            if revision is pd.NaT or revision.tzinfo is None:
                raise ValueError('Explicit source revision date or timezone required')
            revision=revision.tz_convert('UTC')
        revision_clocks.append(revision)
    published=max([bound,*revision_clocks]);available=published+pd.Timedelta(hours=latency_hours)
    audit=dict(source_url=source_url,content_sha256=content_sha256,visible_publication_date=str(publication),
        publication_date_upper_bound=bound.isoformat(),published_at=published.isoformat(),available_at=available.isoformat(),
        explicit_revision_clocks=[x.isoformat()for x in revision_clocks],
        original_historical_bytes_certified=False,revision_history_certified=False,canonical_present=bool(canonical),
        forecast_statistic='consensus_unspecified',source_statistic_not_inferred=True,
        reference_period=reference_period,expected_release_at=release.isoformat(),forecast=None)
    if available>=release:
        return {**audit,'status':'unknown_source_not_available_before_release'}
    tables=[]
    for table in soup.select('table'):
        rows=table.select('tr')
        if not rows:continue
        header=[_text(x)for x in rows[0].find_all(['th','td'],recursive=False)]
        if (len(header)==8 and header[:2]==['Ccy','Date'] and header[2]in {'GMT','BST'}
                and header[3:7]==['Indicator/Event','Period','Consensus','Previous']
                and header[7]=='Mkt Moving'):
            tables.append((table,rows,header))
    if len(tables)!=1:
        raise ValueError('One explicit weekly Consensus calendar table required')
    table,rows,header=tables[0]
    caption=next((p for p in table.find_all_next('p')if table not in p.parents),None)
    if caption is None or not re.fullmatch(r'Source:\s*\S.*',_text(caption),re.IGNORECASE):
        raise ValueError('Explicit adjacent original calendar source caption required')
    audit['calendar_source_caption']=_text(caption)
    cells=[[_text(c)for c in row.find_all(['th','td'],recursive=False)]for row in rows[1:]]
    if not cells or any(len(row)!=8 for row in cells):
        raise ValueError('Complete explicit weekly row widths required')
    dates=_table_dates([row[1]for row in cells],publication)
    matches=[]
    for row,day in zip(cells,dates,strict=True):
        if row[0]!='USD' or re.sub(r'\s+','',row[3]).casefold()not in {'cpiyoy','cpi(yoy)'}:
            continue
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',row[2]):
            raise ValueError('Explicit source calendar time required')
        hour,minute=map(int,row[2].split(':'));offset=1 if header[2]=='BST'else 0
        instant=pd.Timestamp(datetime(day.year,day.month,day.day,hour,minute,
            tzinfo=timezone(timedelta(hours=offset)))).tz_convert('UTC')
        london=instant.tz_convert('Europe/London')
        if london.utcoffset()!=timedelta(hours=offset):
            raise ValueError('Source calendar GMT/BST disagrees with London season')
        if instant!=release:continue
        expected_month=pd.Period(reference_period,freq='M')
        period_names={expected_month.strftime('%b').casefold(),expected_month.strftime('%B').casefold()}
        if row[4].casefold()not in period_names:
            return {**audit,'status':'unknown_reference_period_mismatch','source_row':row}
        if str(pd.Timestamp(day).to_period('M')-1)!=reference_period:
            return {**audit,'status':'unknown_reference_release_month_mismatch','source_row':row}
        matches.append(row)
    if len(matches)!=1:
        return {**audit,'status':'unknown_missing_or_duplicate_matching_headline_calendar_row','matching_rows':len(matches)}
    row=matches[0];literal=row[5]
    value=float(literal[:-1])if re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)%',literal)else np.nan
    if not np.isfinite(value):
        return {**audit,'status':'unknown_calendar_consensus_value','source_row':row}
    forecast=dict(release_id='CPI_YOY:'+reference_period,series_id='CPI_YOY',reference_period=reference_period,
        unit='percent',transformation='YoY',seasonal_adjustment='NSA',value=value,
        version_id='MUFG_weekly_calendar:'+content_sha256,published_at=published.isoformat(),available_at=available.isoformat(),
        source_url=source_url,content_sha256=content_sha256,forecast_source_id='MUFG_weekly_calendar',forecast_statistic='consensus_unspecified')
    return {**audit,'status':'known_calendar_forecast','source_row':row,'forecast':forecast,
        'measurement_mapping':'Declared exactUSD/CPIYoY->BLSheadlinepercentYoYNSA;not source-literal adjustment metadata'}
