"""Local Legacy futures-only positioning inputs and explicit modeled clocks.

Current CFTC year archives do not certify historical vintages or first receipt.
These functions do not produce stock scores, allocations or account returns.
"""
from __future__ import annotations

from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation
import hashlib
import io
from pathlib import Path
import re
import zipfile

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd


FIELDS={'market_name':'Market and Exchange Names','report_date':'As of Date in Form YYYY-MM-DD',
    'market_code':'CFTC Contract Market Code','open_interest':'Open Interest (All)',
    'noncommercial_long':'Noncommercial Positions-Long (All)',
    'noncommercial_short':'Noncommercial Positions-Short (All)'}
POSITION_FIELDS=[*FIELDS,'noncommercial_net','source_status','source_url','content_sha256']
SPECIAL_FIELDS=['report_date','publication_date_bound','source_url','content_sha256','binding']
SPECIAL_URL='https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm'


def _bytes(body,digest,limit):
    if (not isinstance(body,bytes)or not body or len(body)>limit or not isinstance(digest,str)
            or not re.fullmatch('[0-9a-f]{64}',digest)or hashlib.sha256(body).hexdigest()!=digest):
        raise ValueError('Exact bounded original source bytes and SHA256 required')


def _count(value):
    if not isinstance(value,str)or not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)',value.strip()):return np.nan
    try:number=Decimal(value.strip().replace(',',''))
    except InvalidOperation:return np.nan
    return int(number)if number.is_finite()and number>=0 and number<2**53 else np.nan


def parse_legacy_cftc_archives(receipts,*,end_date):
    """Parse only exact13874A Legacy futures-only rows through the requested end.

    Spreading positions, the micro-consolidated13874+ series, TFF classifications
    and futures/options-combined archives never substitute. Invalid latest
    numeric observations remain explicit unknown rows, not deleted history.
    """
    cutoff=pd.Timestamp(end_date)
    if cutoff is pd.NaT or cutoff.tzinfo is not None or cutoff!=cutoff.normalize():
        raise ValueError('Explicit naive normalized observation cutoff required')
    if not isinstance(receipts,list)or not receipts:raise ValueError('Explicit source receipts required')
    rows=[];years=set()
    for receipt in receipts:
        year=receipt['year'];url=receipt['url']
        if (isinstance(year,bool)or not isinstance(year,int)or year in years
                or url!=f'https://www.cftc.gov/files/dea/history/deacot{year}.zip'
                or receipt.get('status')!=200 or not receipt.get('complete')):
            raise ValueError('Unique original Legacy futures-only year receipt required')
        years.add(year);body=Path(receipt['path']).read_bytes();_bytes(body,receipt['sha256'],8*1024**2)
        with zipfile.ZipFile(io.BytesIO(body))as archive:
            files=[entry for entry in archive.infolist()if not entry.is_dir()]
            if (len(files)!=1 or files[0].filename!='annual.txt' or files[0].file_size>64*1024**2
                    or files[0].flag_bits&1):raise ValueError('One bounded unencrypted annual.txt required')
            raw=archive.read(files[0]);frame=pd.read_csv(io.BytesIO(raw),dtype=str,keep_default_na=False)
        if not set(FIELDS.values())<=set(frame):raise ValueError('Literal Legacy futures-only source fields required')
        selected=frame[frame[FIELDS['market_code']].str.strip().eq('13874A')].copy()
        dates=pd.to_datetime(selected[FIELDS['report_date']],format='%Y-%m-%d',errors='coerce')
        if dates.isna().any():raise ValueError('Exact selected-contract report dates required')
        selected=selected.loc[dates<=cutoff];dates=dates.loc[dates<=cutoff]
        for (_,source),day in zip(selected.iterrows(),dates,strict=True):
            row={key:source[field].strip()for key,field in FIELDS.items()}
            row['report_date']=day
            for field in ['open_interest','noncommercial_long','noncommercial_short']:row[field]=_count(row[field])
            valid=(bool(re.search(r'E-MINI\s+S&P\s*500',row['market_name'],re.IGNORECASE))
                and all(np.isfinite(row[k])for k in ['open_interest','noncommercial_long','noncommercial_short'])
                and row['open_interest']>0 and max(row['noncommercial_long'],row['noncommercial_short'])<=row['open_interest'])
            row.update(noncommercial_net=row['noncommercial_long']-row['noncommercial_short']if valid else np.nan,
                source_status='known'if valid else'unknown_source_identity_or_position_counts',
                source_url=url,content_sha256=receipt['sha256'])
            rows.append(row)
    result=pd.DataFrame(rows,columns=POSITION_FIELDS).sort_values('report_date').reset_index(drop=True)
    if result.report_date.duplicated().any():raise ValueError('One immutable contract observation per report date required')
    return result


def parse_cftc_special_publications(body,source_url,content_sha256):
    """Retain the latest bound across all published postponement schedules.

    Two2025tables disagree after acceleration. Their maximum per report date
    is a conservative bound, not certification that either intended schedule
    was the actual release.2023ION prose supplies dated catch-up announcements.
    """
    if source_url!=SPECIAL_URL:raise ValueError('Original CFTC special-announcements source required')
    _bytes(body,content_sha256,2*1024**2)
    soup=BeautifulSoup(body.decode('utf-8',errors='strict'),'html.parser');events=[]
    compact=lambda node:' '.join(node.get_text(' ',strip=True).split())
    def date(cell):
        match=re.search(r'\d{2}/\d{2}/20\d{2}',cell)
        if not match:raise ValueError('Explicit COT schedule date required')
        return pd.Timestamp(datetime.strptime(match[0],'%m/%d/%Y').date())
    for table in soup.select('table'):
        trs=table.select('tr')
        if not trs:continue
        header=[compact(c)for c in trs[0].find_all(['td','th'],recursive=False)]
        if header!=['COT Report Date','Original Publish Date','New Publish Date']:continue
        for tr in trs[1:]:
            cells=[compact(c)for c in tr.find_all(['td','th'],recursive=False)]
            if len(cells)!=3:raise ValueError('Complete postponement schedule rows required')
            report,original,publish=map(date,cells)
            if publish<original or original<=report:raise ValueError('Ordered postponement dates required')
            events.append(dict(report_date=report,publication_date_bound=publish,binding='all_schedule_versions_max'))
    text=compact(soup)
    headings=list(re.finditer(r'(?:January|February|March)\s+\d{1,2},\s+2023:',text))
    for i,heading in enumerate(headings):
        chunk=text[heading.end():headings[i+1].start()if i+1<len(headings)else len(text)]
        original=re.search(r'originally scheduled to be published on ([A-Za-z]+\s+\d{1,2},\s+2023)',chunk)
        if not original:continue
        published=pd.Timestamp(datetime.strptime(heading[0].rstrip(':'),'%B %d, %Y').date())
        planned=pd.Timestamp(datetime.strptime(original[1],'%B %d, %Y').date())
        if planned.weekday()!=4 or published<planned:raise ValueError('Explicit ION planned-Friday binding required')
        events.append(dict(report_date=planned-pd.Timedelta(days=3),publication_date_bound=published,binding='dated_2023_ION_catchup'))
    frame=pd.DataFrame(events)
    if frame.empty:return pd.DataFrame(columns=SPECIAL_FIELDS)
    rows=[]
    for report,group in frame.groupby('report_date',sort=True):
        rows.append(dict(report_date=report,publication_date_bound=group.publication_date_bound.max(),
            source_url=source_url,content_sha256=content_sha256,binding='|'.join(sorted(set(group.binding)))))
    return pd.DataFrame(rows,columns=SPECIAL_FIELDS)


def monthly_cftc_position_states(positions,special_publications,decisions):
    """Native common-state inputs at actual month-end closes, no portfolio rule.

    Clock/age parameters are explicit fixed local contracts:10calendar days at
    16:30NewYork, max21-day report age. Known exceptional publication periods
    require explicit bound rows. Missing/zero latest observations cannot revive
    an older direction. These are modeled upper bounds, not feed timestamps.
    """
    import exchange_calendars as xcals
    if (not isinstance(decisions,pd.DatetimeIndex)or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.equals(decisions.normalize())):
        raise ValueError('Ordered unique naive normalized month-end decisions required')
    if not set(POSITION_FIELDS)<=set(positions)or not set(SPECIAL_FIELDS)<=set(special_publications):
        raise ValueError('Explicit position and special-publication schemas required')
    frame=positions.copy();special=special_publications.copy()
    for x,key in [(frame,'report_date'),(special,'report_date'),(special,'publication_date_bound')]:
        x[key]=pd.to_datetime(x[key],errors='raise')
        if x[key].dt.tz is not None or x[key].isna().any()or not x[key].eq(x[key].dt.normalize()).all():
            raise ValueError('Naive normalized source dates required')
    if frame.report_date.duplicated().any()or special.report_date.duplicated().any():
        raise ValueError('Unique observation/publication date bindings required')
    frame=frame[frame.report_date<=decisions[-1]].copy()
    bounds=dict(zip(special.report_date,special.publication_date_bound,strict=True));available=[];normal_bounds=[]
    for day in frame.report_date:
        normal=(day+pd.Timedelta(days=10,hours=16,minutes=30)).tz_localize('America/New_York').tz_convert('UTC')
        exceptional=(pd.Timestamp('2023-01-31')<=day<=pd.Timestamp('2023-03-14')
            or pd.Timestamp('2025-09-30')<=day<=pd.Timestamp('2026-01-20'))
        if exceptional and day not in bounds:known=pd.NaT
        elif day in bounds:
            upper=(bounds[day]+pd.Timedelta(days=1,hours=1)).tz_localize('America/New_York').tz_convert('UTC')
            known=max(normal,upper)
        else:known=normal
        normal_bounds.append(normal);available.append(known)
    frame['available_at']=pd.to_datetime(available,utc=True)
    frame['normal_bound']=pd.to_datetime(normal_bounds,utc=True)
    cal=xcals.get_calendar('XNYS',start=decisions[0]-pd.Timedelta(days=35),end=decisions[-1]+pd.Timedelta(days=35))
    sessions=cal.sessions_in_range(decisions[0].to_period('M').start_time,decisions[-1].to_period('M').end_time.normalize())
    month_ends=pd.Series(sessions,index=sessions).groupby(sessions.to_period('M')).max()
    if not decisions.isin(month_ends).all():raise ValueError('Actual venue month-end sessions required')
    rows=[]
    for decision in decisions:
        cutoff=cal.session_close(decision);row=dict(decision=decision,decision_at=cutoff,report_date=pd.NaT,
            available_at=pd.NaT,age_days=np.nan,noncommercial_net=np.nan,state_known=False,risk_high=None,
            status='unknown_no_published_report',source_url=None,content_sha256=None,clock_is_modeled=True)
        unresolved=frame[frame.available_at.isna()&frame.normal_bound.le(cutoff)]
        visible=frame[frame.available_at.le(cutoff)].sort_values('report_date')
        if len(unresolved)and (visible.empty or unresolved.report_date.max()>visible.report_date.max()):
            row['status']='unknown_missing_exceptional_publication_bound'
        elif len(visible):
            source=visible.iloc[-1];age=(decision-source.report_date).days
            row.update(report_date=source.report_date,available_at=source.available_at,age_days=age,
                noncommercial_net=source.noncommercial_net,source_url=source.source_url,content_sha256=source.content_sha256)
            if age>21:row['status']='unknown_stale_report'
            elif source.source_status!='known'or not np.isfinite(source.noncommercial_net):row['status']='unknown_latest_source_position'
            elif source.noncommercial_net==0:row['status']='neutral_zero_noncommercial_net'
            else:row.update(state_known=True,risk_high=bool(source.noncommercial_net<0),status='known')
        rows.append(row)
    return pd.DataFrame(rows)
