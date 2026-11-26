"""Original BLS release parsing and causal macro snapshots for native research."""
import re
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.historical_events import _utc


def parse_bls_release(text,kind,source_url,content_sha256,*,latency_hours=1):
    """Extract release facts, never label them an expectation surprise.

    The publication clock comes from the embargo header, not a reader-service
    timestamp. CPI annual changes come from Table A's final unadjusted column;
    unemployment is the current national rate in the release narrative.
    """
    if kind not in {'cpi','empsit'} or not isinstance(text,str) or not re.fullmatch('[0-9a-f]{64}',content_sha256):
        raise ValueError('BLS kind,text and content SHA256 required')
    if not source_url.startswith('https://www.bls.gov/news.release/archives/'):
        raise ValueError('Original BLS publisher required')
    if not np.isfinite(latency_hours) or latency_hours<0:raise ValueError('Nonnegative processing latency required')
    flat=' '.join(text.replace('−','-').replace('‑','-').split())
    clock=re.search(r'(\d{1,2}:\d{2})\s*a\.m\.\s*\(ET\)\s*(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s*)?([A-Za-z]+\s+\d{1,2},\s+\d{4})',flat)
    heading='CONSUMER PRICE INDEX' if kind=='cpi' else 'THE EMPLOYMENT SITUATION'
    period=re.search(heading+r'[^A-Za-z0-9]+([A-Za-z]+\s+\d{4})',flat,re.I)
    if not clock or not period or clock.start()>period.start():raise ValueError('Original embargo clock and period heading required')
    published=pd.Timestamp(clock[2]+' '+clock[1],tz='America/New_York');reference=pd.Period(pd.Timestamp(period[1]),freq='M')
    url_date=re.search(r'/'+kind+r'_(\d{2})(\d{2})(\d{4})\.htm$',source_url)
    if not url_date:raise ValueError('Original BLS archive URL required')
    month,day,year=url_date.groups()
    if published.strftime('%Y-%m-%d')!=f'{year}-{month}-{day}' or reference.end_time.date()>=published.date():
        raise ValueError('Release URL,publication and economic period clocks inconsistent')
    values={}
    if kind=='cpi':
        start=flat.find('Table A.')
        if start<0:raise ValueError('CPI Table A required')
        table=flat[start:]
        counts=[]
        for series,label in [('CPI_YOY',r'All items'),('CORE_CPI_YOY',r'All items less food and\s+energy')]:
            match=re.search(label+r'(?:\s*\(\d+\))?[\s.|]*([+\-\d.(),|\s]+)',table,re.I)
            numbers=re.findall(r'[-+]?(?:\d+\.\d*|\.\d+|\d+)',match[1]) if match else []
            if len(numbers)<4:raise ValueError('CPI annual table row not admitted: '+series)
            values[series]=float(numbers[-1])
            counts.append(len(numbers))
        if counts[0]!=counts[1]:raise ValueError('CPI rows have inconsistent observed column counts')
        # A second narrative path prevents a missing annual cell from making
        # the previous monthly cell look like a valid year-over-year change.
        sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',flat[period.end():start])
        for series,label in [('CPI_YOY',r'all items index'),('CORE_CPI_YOY',r'all items less food and energy(?: index)?')]:
            candidates=[]
            for sentence in sentences:
                if not re.search(r'12[ -]months?|last year',sentence,re.I):continue
                found=re.search(label+r'\s+(?:also\s+)?(rose|increased|advanced|fell|declined|decreased)\s+([\d.]+)\s+percent',sentence,re.I)
                if found:candidates.append(float(found[2])*(-1 if found[1].lower() in {'fell','declined','decreased'} else 1))
            if not any(abs(v-values[series])<1e-10 for v in candidates):raise ValueError('CPI narrative/table annual crosscheck failed: '+series)
    else:
        narrative=flat[period.end():period.end()+3000]
        match=re.search(r'\bunemployment rate\b[^0-9]{0,100}(?:\d+(?:\.\d+)?\s*percentage points?\s*,?\s*to\s*)?(\d+(?:\.\d+)?)\s*percent\b',narrative,re.I)
        if not match:raise ValueError('Current national unemployment rate not admitted')
        values['UNRATE']=float(match[1])
        start=flat.find('Table A-1.')
        table_match=re.search(r'Unemployment rate\s+([\d.\s,\-()+|]+)',flat[start:],re.I) if start>=0 else None
        numbers=re.findall(r'\d+(?:\.\d+)?',table_match[1]) if table_match else []
        if len(numbers)<3 or abs(values['UNRATE']-float(numbers[-1]))>1e-10:
            raise ValueError('Unemployment narrative/TableA1 level crosscheck failed')
    rows=[]
    for series,value in values.items():
        if not np.isfinite(value) or not (-100<value<100) or (series=='UNRATE' and value<0):raise ValueError('Invalid macro percentage')
        rows.append(dict(series_id=series,reference_period=str(reference),value=value,unit='percent',published_at=published.isoformat(),
            available_at=(published+pd.Timedelta(hours=latency_hours)).isoformat(),version_id='original_archive',source_url=source_url,content_sha256=content_sha256))
    return rows


def macro_release_snapshots(releases,decisions,*,series_ids,lag_months=3,max_reference_age_days=90,calendar_name='XNYS'):
    """Latest known reference period and exact calendar lag at actual closes.

    A newly available correction of an older period cannot become the current
    economic reading or refresh its age. Missing periods are never compressed.
    Each historical period uses its most recent admitted version at the cutoff.
    """
    required={'series_id','reference_period','value','published_at','available_at','version_id','source_url','content_sha256'}
    if (not isinstance(releases,pd.DataFrame) or not required<=set(releases) or releases.empty
            or not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.equals(decisions.normalize())):
        raise ValueError('Release schema and unique ordered local decision sessions required')
    if (isinstance(lag_months,bool) or not isinstance(lag_months,int) or lag_months<1
            or isinstance(max_reference_age_days,bool) or not isinstance(max_reference_age_days,int) or max_reference_age_days<1
            or not series_ids or len(set(series_ids))!=len(series_ids)):
        raise ValueError('Positive exact calendar lag,freshness and unique series required')
    frame=releases.copy();frame['published_at']=_utc(frame.published_at,'published_at');frame['available_at']=_utc(frame.available_at,'available_at')
    frame['reference_period']=pd.PeriodIndex(frame.reference_period,freq='M')
    frame['value']=pd.to_numeric(frame.value,errors='coerce')
    if (frame.available_at<frame.published_at).any() or not np.isfinite(frame.value).all():raise ValueError('Valid known clocks and finite values required')
    if frame.duplicated(['series_id','reference_period','available_at']).any():raise ValueError('Conflicting macro vintage clocks')
    if not frame.content_sha256.map(lambda x:isinstance(x,str) and bool(re.fullmatch('[0-9a-f]{64}',x))).all():raise ValueError('Content hashes required')
    for row in frame.itertuples():
        if row.reference_period.end_time.date()>=row.published_at.tz_convert('America/New_York').date():raise ValueError('Economic period cannot follow publication')
    calendar=xcals.get_calendar(calendar_name,start=decisions[0]-pd.Timedelta(days=7),end=decisions[-1]+pd.Timedelta(days=7))
    if not decisions.isin(calendar.sessions_in_range(decisions[0],decisions[-1])).all():raise ValueError('Actual exchange sessions required')
    output=[]
    for decision in decisions:
        cutoff=calendar.session_close(decision);known=frame[(frame.available_at<=cutoff)&(frame.published_at<=cutoff)].sort_values('available_at')
        for series in series_ids:
            rows=known[known.series_id.eq(series)].drop_duplicates('reference_period',keep='last').set_index('reference_period')
            record=dict(decision=decision,decision_close=cutoff,series_id=series,status='unknown_no_release',reference_period=None,value=np.nan,lag_value=np.nan,delta=np.nan,available_at=pd.NaT)
            if len(rows):
                period=rows.index.max();current=rows.loc[period];previous=period-lag_months
                age=(decision.date()-period.end_time.date()).days
                record.update(reference_period=str(period),value=float(current.value),available_at=current.available_at,version_id=current.version_id,source_url=current.source_url,age_days=age)
                if age>max_reference_age_days:record['status']='unknown_stale_reference'
                elif previous not in rows.index:record['status']='unknown_missing_exact_lag'
                else:record.update(status='known',lag_value=float(rows.loc[previous].value),delta=float(current.value-rows.loc[previous].value))
            output.append(record)
    return pd.DataFrame(output)
