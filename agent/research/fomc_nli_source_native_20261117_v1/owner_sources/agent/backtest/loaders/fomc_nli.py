"""Local fixed NLI policy inputs and causal common-macro states, not stock IC."""
import hashlib
import re
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.historical_events import _utc
from src.quantlib.frozen_nli import REVISION, WEIGHTS_SHA


def admit_policy_classifications(documents, classifications):
    required = {'event_id','text','text_sha256','content_sha256','source_url','published_at','available_at'}
    if not isinstance(documents,pd.DataFrame) or documents.empty or not required<=set(documents) or documents.event_id.duplicated().any():
        raise ValueError('Unique original statement documents required')
    if not isinstance(classifications,dict) or set(classifications)!=set(documents.event_id):
        raise ValueError('Exactly one classification per document required')
    frame = documents.copy()
    for column in ['published_at','available_at']:
        frame[column] = _utc(frame[column],column)
    if not frame.available_at.is_monotonic_increasing or frame.available_at.duplicated().any() or (frame.available_at<frame.published_at+pd.Timedelta(hours=1)).any():
        raise ValueError('Ordered original release plus processing bound required')
    rows = []
    for row in frame.to_dict('records'):
        result = classifications[row['event_id']]
        if not isinstance(row['text'],str) or hashlib.sha256(row['text'].encode()).hexdigest()!=row['text_sha256'] or result['text_sha256']!=row['text_sha256']:
            raise ValueError('Exact original text binding required')
        if not isinstance(row['source_url'],str) or not row['source_url'].startswith('https://www.federalreserve.gov/') or not re.fullmatch('[a-f0-9]{64}',row['content_sha256']):
            raise ValueError('Original Fed source identity required')
        if result['model_identity']['revision']!=REVISION or result['model_identity']['weights_sha256']!=WEIGHTS_SHA:
            raise ValueError('Exact pre-window model required')
        scores = result['scores']
        if set(scores)!={'hawkish','dovish','neutral'} or any(not isinstance(v,(float,int)) or not 0<=v<=1 for v in scores.values()) or abs(sum(scores.values())-1)>1e-10:
            raise ValueError('Normalized finite stance scores required')
        stance = max(['hawkish','dovish','neutral'],key=scores.__getitem__)
        if result['stance']!=stance:
            raise ValueError('Fixed argmax required')
        rows.append({**{k:row[k] for k in required if k!='text'},'stance':stance,
                     **{f'{k}_score':v for k,v in scores.items()}})
    return pd.DataFrame(rows)


def monthly_policy_states(events, decisions):
    if not isinstance(events,pd.DataFrame) or events.empty or not {'event_id','published_at','available_at','stance'}<=set(events):
        raise ValueError('Admitted policy events required')
    events = events.copy()
    for field in ['published_at','available_at']:
        events[field]=_utc(events[field],field)
    if events.event_id.duplicated().any() or events.available_at.duplicated().any() or not events.available_at.is_monotonic_increasing or (events.available_at<events.published_at+pd.Timedelta(hours=1)).any():
        raise ValueError('Ordered unique sourced release clocks required')
    if not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.equals(decisions.normalize()):
        raise ValueError('Explicit unique ordered naive decision dates required')
    first,last=decisions[0].to_period('M').start_time,decisions[-1].to_period('M').end_time.normalize()
    cal=xcals.get_calendar('XNYS',start=first-pd.Timedelta(days=7),end=last+pd.Timedelta(days=7))
    sessions=cal.sessions_in_range(first,last)
    ends=pd.Series(sessions,index=sessions).groupby(sessions.to_period('M')).max()
    if not decisions.isin(pd.DatetimeIndex(ends)).all():
        raise ValueError('Actual XNYS month-end sessions required')
    model_available=pd.Timestamp('2023-03-22T08:35:38Z')+pd.Timedelta(hours=1)
    rows=[]
    for decision in decisions:
        clock=cal.session_close(decision)
        row=dict(decision=decision,decision_at=clock,event_id=None,stance=None,state_known=False,status='unknown_no_statement')
        available=events[(events.published_at<=clock)&(events.available_at<=clock)]
        if clock<model_available:
            row['status']='unknown_model_not_available'
        elif len(available):
            latest=available.iloc[-1]
            row['event_id']=latest.event_id
            if clock-latest.published_at>pd.Timedelta(days=90):
                row['status']='unknown_stale_latest_statement'
            elif latest.stance not in ['hawkish','dovish','neutral']:
                row['status']='unknown_invalid_latest_stance'
            else:
                row.update(stance=latest.stance,state_known=True,status='known')
        rows.append(row)
    return pd.DataFrame(rows)
