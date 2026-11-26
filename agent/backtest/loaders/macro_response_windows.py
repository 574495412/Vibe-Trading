"""Native macro-window adapter around the existing post-availability owner."""
import hashlib
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.filing_windows import admitted_filing_windows
from backtest.loaders.historical_events import _utc


def admitted_macro_response_windows(events,sessions,decisions,*,reaction_closes=5,max_age_days=30):
    """Choose one latest completed window; merge equal-window provenance.

    Pre-admitted availability clocks enter the existing owner with zero added
    lag. A window's five closes contain four wholly post-first-close returns.
    This is a local macro adapter, not a filing or high-frequency shock model.
    """
    required={'event_id','event_type','published_at','available_at','source_url','content_sha256'}
    if not isinstance(events,pd.DataFrame) or not required<=set(events) or events.event_id.duplicated().any():raise ValueError('Unique pre-admitted macro events required')
    if (not isinstance(sessions,pd.DatetimeIndex) or sessions.empty or sessions.tz is not None or not sessions.is_unique or not sessions.is_monotonic_increasing
            or not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(sessions).all()):raise ValueError('Unique ordered exchange sessions and observed decisions required')
    if type(max_age_days) is not int or max_age_days<1:raise ValueError('Positive event expiry required')
    calendar=xcals.get_calendar('XNYS',start=sessions[0]-pd.Timedelta(days=7),end=sessions[-1]+pd.Timedelta(days=7))
    if not sessions.equals(calendar.sessions_in_range(sessions[0],sessions[-1])):raise ValueError('Complete XNYS session grid required')
    frame=events.copy();frame['published_at']=_utc(frame.published_at,'publication');frame['available_at']=_utc(frame.available_at,'availability')
    if (frame.available_at<frame.published_at).any():raise ValueError('Availability cannot precede publication')
    records=[];source={}
    for event in frame.to_dict('records'):
        if not isinstance(event['event_id'],str) or not event['event_id']:raise ValueError('Stable string event identity required')
        number=str(int.from_bytes(hashlib.sha256(event['event_id'].encode()).digest(),'big'))
        source[number]=event;records.append(dict(stock_code='MARKET',news_id=number,language='en',release_utc=event['available_at'].isoformat()))
    closes=calendar.schedule.close.reindex(sessions)
    raw=admitted_filing_windows(records,session_closes=closes,decision_clocks=closes.reindex(decisions),reaction_closes=reaction_closes,lag=pd.Timedelta(0),max_age=pd.Timedelta(days=max_age_days))
    groups={}
    for window in raw['windows']:
        groups.setdefault(tuple(window['sessions']),[]).append(source[window['news_id']])
    chosen=[]
    for window in raw['chosen']:
        publications=groups[tuple(window['sessions'])]
        chosen.append(dict(decision=window['decision'],decision_close=window['decision_utc'],sessions=window['sessions'],completion_at=window['window_close_utc'],
            available_at=max(p['available_at'] for p in publications).isoformat(),source_event_ids=sorted(p['event_id'] for p in publications),event_types=sorted(set(p['event_type'] for p in publications))))
    return dict(chosen=chosen,raw_event_windows=len(raw['windows']),distinct_completed_windows=len(groups),merged_same_window_events=len(raw['windows'])-len(groups),
        unfinished_events=len(raw['skipped']),endpoint_convention=raw['endpoint_convention'],owner='backtest.loaders.filing_windows.admitted_filing_windows',historical_feed_vintage_certified=False)


def prepared_response_endpoints(close,benchmark,decisions,windows,*,event_mask=None):
    """Admit complete feature-price windows only; no factor or account return."""
    if not isinstance(close,pd.DataFrame) or not isinstance(benchmark,pd.Series) or not close.index.equals(benchmark.index) or not close.index.is_unique or not close.columns.is_unique:raise ValueError('Aligned unique stock/benchmark price axes required')
    if not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(close.index).all():raise ValueError('Observed decision labels required')
    if event_mask is None:event_mask=pd.DataFrame(False,index=close.index,columns=close.columns)
    if not event_mask.index.equals(close.index) or not event_mask.columns.equals(close.columns) or event_mask.isna().any().any() or not all(pd.api.types.is_bool_dtype(v) for v in event_mask.dtypes):raise ValueError('Known aligned boolean event mask required')
    frames={name:pd.DataFrame(np.nan,index=decisions,columns=close.columns) for name in ['close','window_stock_start','window_benchmark_start','window_benchmark_end']};seen=set();coverage=[]
    for window in windows:
        day=pd.Timestamp(window['decision']);span=pd.DatetimeIndex(window['sessions'])
        if day not in decisions or day in seen or len(span)<2 or not span.isin(close.index).all() or span[-1]>day:raise ValueError('Unique completed response window per observed decision required')
        locations=close.index.get_indexer(span)
        if not np.all(np.diff(locations)==1):raise ValueError('Consecutive response sessions required')
        seen.add(day);values=close.reindex(span).to_numpy(dtype=float);market=benchmark.reindex(span).to_numpy(dtype=float)
        valid=np.isfinite(values).all(axis=0)&(values>0).all(axis=0)&~event_mask.reindex(span).to_numpy().any(axis=0)
        valid &= bool(np.isfinite(market).all() and (market>0).all())
        for field,value in [('close',close.loc[span[-1]]),('window_stock_start',close.loc[span[0]]),('window_benchmark_start',market[0]),('window_benchmark_end',market[-1])]:frames[field].loc[day]=np.where(valid,value,np.nan)
        coverage.append(dict(decision=str(day.date()),first_close=str(span[0].date()),last_close=str(span[-1].date()),sessions=len(span),accepted_stocks=int(valid.sum())))
    return dict(panel=frames,coverage=coverage)
