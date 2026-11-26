"""Native timestamped historical event inputs for macro and company news.

This extension complements the RSS provider's legacy date schema. It never
fetches live headlines while replaying history and never computes account NAV.
"""
import re
import numpy as np
import pandas as pd
import exchange_calendars as xcals

EVENT_FIELDS=('event_id','version_id','published_at','available_at','event_type','symbol','score','source_url','content_sha256')


def _utc(values,name):
    parsed=[]
    for value in values:
        stamp=pd.Timestamp(value)
        if pd.isna(stamp) or stamp.tzinfo is None:
            raise ValueError(f'{name} requires explicit timezone-aware instants')
        parsed.append(stamp.tz_convert('UTC'))
    return pd.DatetimeIndex(parsed,tz='UTC')


def score_historical_events(events, decisions, *, symbol='*', calendar_name='XNYS',
                            coverage=None, include_market_events=False, decay_lambda=.1,min_score_threshold=.2,lookback_days=30):
    """Score only versions known by each actual exchange-session close.

    Coverage is an explicit source/corpus contract, not inferred from absent
    headlines: columns `symbol,start_at,end_at` describe complete source windows.
    A score is unknown unless the entire requested lookback is covered. A `*`
    source is market-wide. Company queries may explicitly include market events;
    both source scopes then need complete coverage independently.
    Revisions supersede earlier versions only from their availability instant.
    """
    if (not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.equals(decisions.normalize())):
        raise ValueError('Unique ordered local session labels required')
    if (not isinstance(events,pd.DataFrame) or not set(EVENT_FIELDS)<=set(events)
            or not isinstance(symbol,str) or not symbol):
        raise ValueError('Historical event schema and symbol required')
    if (not np.isfinite(decay_lambda) or decay_lambda<0 or not np.isfinite(min_score_threshold)
            or not 0<=min_score_threshold<=1 or isinstance(lookback_days,bool)
            or not isinstance(lookback_days,int) or lookback_days<1):
        raise ValueError('Valid decay,threshold and lookback required')
    frame=events.loc[:,EVENT_FIELDS].drop_duplicates().copy()
    for field in ['event_id','version_id','event_type','symbol','source_url','content_sha256']:
        if not frame[field].map(lambda x:isinstance(x,str) and bool(x.strip())).all():
            raise ValueError('Nonempty event identities and provenance required')
    if not frame.content_sha256.map(lambda x:bool(re.fullmatch('[0-9a-f]{64}',x))).all():
        raise ValueError('SHA256 content hashes required')
    frame['published_at']=_utc(frame.published_at,'published_at')
    frame['available_at']=_utc(frame.available_at,'available_at')
    if (frame.available_at<frame.published_at).any():raise ValueError('Availability cannot precede publication')
    score=pd.to_numeric(frame.score,errors='coerce')
    if not (np.isfinite(score)&score.between(-1,1)).all():raise ValueError('Finite scores in [-1,1] required')
    frame['score']=score
    if frame.duplicated(['event_id','version_id']).any() or frame.duplicated(['event_id','available_at']).any():
        raise ValueError('Conflicting event versions or availability instants')
    if (frame.groupby('event_id').symbol.nunique()>1).any() or (frame.groupby('event_id').event_type.nunique()>1).any():
        raise ValueError('Event identity cannot change symbol or type')
    if coverage is None:coverage=pd.DataFrame(columns=['symbol','start_at','end_at'])
    if not isinstance(coverage,pd.DataFrame) or not {'symbol','start_at','end_at'}<=set(coverage):
        raise ValueError('Explicit corpus coverage schema required')
    coverage=coverage.copy();coverage['start_at']=_utc(coverage.start_at,'coverage start');coverage['end_at']=_utc(coverage.end_at,'coverage end')
    if (coverage.end_at<coverage.start_at).any():raise ValueError('Ordered source coverage interval required')
    calendar=xcals.get_calendar(calendar_name,start=decisions[0]-pd.Timedelta(days=7),end=decisions[-1]+pd.Timedelta(days=7))
    if not decisions.isin(calendar.sessions_in_range(decisions[0],decisions[-1])).all():
        raise ValueError('Decisions must be actual exchange sessions')
    scopes=list(dict.fromkeys([symbol]+(['*'] if include_market_events else [])))
    relevant=frame[frame.symbol.isin(scopes)].sort_values('available_at')
    intervals={scope:coverage[coverage.symbol.eq(scope)].sort_values('start_at') for scope in scopes}
    results=[]
    for day in decisions:
        cutoff=calendar.session_close(day);lower=cutoff-pd.Timedelta(days=lookback_days)
        # Union adjacent source coverage intervals; a hole remains unknown.
        completeness=[]
        for scope in scopes:
            reached=lower
            for interval in intervals[scope].itertuples():
                if interval.start_at>reached:break
                if interval.end_at>=reached:reached=max(reached,interval.end_at)
                if reached>=cutoff:break
            completeness.append(bool(len(intervals[scope]) and reached>=cutoff))
        covered=all(completeness)
        known=relevant[(relevant.available_at<=cutoff)&(relevant.published_at<=cutoff)].drop_duplicates('event_id',keep='last')
        known=known[(known.available_at>=lower)&(known.score.abs()>=min_score_threshold)]
        age=(cutoff-known.available_at).dt.total_seconds()/86400
        aggregate=float(np.clip(np.sum(known.score*np.exp(-decay_lambda*age)),-1,1))
        results.append(dict(decision=day,decision_close=cutoff,score=aggregate if covered else np.nan,
            event_count=len(known) if covered else np.nan,coverage_complete=covered,
            selected_versions=tuple(zip(known.event_id,known.version_id)),latest_available_at=known.available_at.max() if len(known) else pd.NaT))
    return pd.DataFrame(results).set_index('decision')


def enrich_with_historical_events(data_map,events,*,coverage,calendar_name='XNYS',**kwargs):
    """Supported native data preparation for SignalEngine event columns."""
    result={}
    for symbol,frame in data_map.items():
        scored=score_historical_events(events,frame.index,symbol=symbol,calendar_name=calendar_name,coverage=coverage,**kwargs)
        enriched=frame.copy();enriched['event_score']=scored.score;enriched['event_count']=scored.event_count
        enriched['event_coverage_complete']=scored.coverage_complete;result[symbol]=enriched
    return result
