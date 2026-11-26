"""Source weekday FOMC cycle and native funded-holdings allocation helpers.

Local research adaptation of Cieslak/Morse/Vissing-Jorgensen and the dated
ReturnAndRisk reference. No market returns, event sentiment or account NAV.
"""
import math
import re
import numpy as np
import pandas as pd

FIELDS=('meeting_id','version_id','meeting_date','published_at','available_at','source_url','content_sha256')

def fomc_cycle_at(schedule, *, as_of):
    """Select only known schedule versions; weekdays include exchange holidays.

    The cycle switches to the upcoming known meeting at day-6; week0 is-1..3,
    then weeks2/4/6 are9..13/19..23/29..33. Outside-6..33 is UNKNOWN, never an
    extrapolated phase. Caller owns completeness of the sourced schedule;
    this function cannot establish historical dissemination from a hash.
    """
    clock=pd.Timestamp(as_of)
    if pd.isna(clock)or clock.tzinfo is None:raise ValueError('Explicit aware cutoff required')
    clock=clock.tz_convert('UTC');day=clock.tz_convert('America/New_York').date()
    if day.weekday()>4:raise ValueError('Weekday observation required')
    if not isinstance(schedule,pd.DataFrame)or not set(FIELDS)<=set(schedule):raise ValueError('Explicit sourced schedule required')
    frame=schedule.loc[:,FIELDS].drop_duplicates().copy()
    for field in ['meeting_id','version_id','source_url']:
        if not frame[field].map(lambda x:isinstance(x,str)and bool(x.strip())).all():raise ValueError('Nonempty source identities required')
    if not frame.content_sha256.map(lambda x:isinstance(x,str)and re.fullmatch('[0-9a-f]{64}',x)is not None).all():raise ValueError('SHA256 required')
    for field in ['published_at','available_at']:
        values=[pd.Timestamp(x)for x in frame[field]]
        if any(pd.isna(x)or x.tzinfo is None for x in values):raise ValueError('Explicit aware source clocks required')
        frame[field]=pd.to_datetime(values,utc=True)
    if (frame.available_at<frame.published_at).any():raise ValueError('Availability before publication')
    dates=[]
    for value in frame.meeting_date:
        if not isinstance(value,str)or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('ISO meeting dates required')
        stamp=pd.Timestamp(value)
        if stamp.dayofweek>4:raise ValueError('Weekday meeting required')
        dates.append(stamp.date())
    frame['meeting_date']=dates
    if frame.duplicated(['meeting_id','version_id']).any()or frame.duplicated(['meeting_id','available_at']).any():raise ValueError('Conflicting schedule versions')
    known=frame[(frame.published_at<=clock)&(frame.available_at<=clock)].sort_values('available_at').drop_duplicates('meeting_id',keep='last')
    if known.meeting_date.duplicated().any():raise ValueError('Conflicting meeting identities')
    candidates=[]
    for row in known.itertuples():
        offset=int(np.busday_count(np.datetime64(row.meeting_date),np.datetime64(day)))
        if offset>=-6:candidates.append((row.meeting_date,offset,row))
    base=dict(known=False,even=None,cycle_day=None,cycle_week=None,meeting_id=None,meeting_date=None,source_available_at=None,
              historical_first_seen_certified=False,schedule_completeness_certified=False)
    if not candidates:return dict(base,reason='no_known_cycle_anchor')
    date,offset,row=max(candidates,key=lambda x:x[0])
    base.update(meeting_id=row.meeting_id,meeting_date=date.isoformat(),source_available_at=row.available_at.isoformat())
    if offset>33:return dict(base,reason='outside_source_cycle_range')
    week=(offset+1)//5
    return dict(base,known=True,even=week in (0,2,4,6),cycle_day=offset,cycle_week=week,reason='known_schedule_cycle')

def cycle_stock_targets(scores,state,*,monthly,gross,top_k=10,n_drop=1):
    """Keep source stock selection monthly; resize funded holdings at phase flips.

    Nonmonthly resizes preserve actual funded notional proportions. A prior
    flat account may re-enter from the latest known monthly ranking. No
    virtual portfolio, capital/cash override or synthetic fill is created.
    """
    if type(monthly)is not bool or not math.isfinite(gross)or not 0<=gross<=1:raise ValueError('Valid monthly flag and unlevered gross required')
    if isinstance(top_k,bool)or not isinstance(top_k,int)or top_k<1 or isinstance(n_drop,bool)or not isinstance(n_drop,int)or not 0<=n_drop<=top_k:raise ValueError('Valid selection limits required')
    positions=state['positions']
    if gross==0:return {}
    if not monthly and positions:
        values={}
        for symbol,position in positions.items():
            price=state['open_prices'].get(symbol);qty=position['size']
            if position['direction']!=1 or not math.isfinite(qty)or qty<=0 or price is None or not math.isfinite(price)or price<=0:raise ValueError('Known native long funded opening holdings required')
            values[symbol]=qty*price
        total=math.fsum(values.values())
        return {symbol:gross*value/total for symbol,value in sorted(values.items())}
    ordered=sorted((s for s,v in scores.items()if math.isfinite(v)and v>0),key=lambda s:(-scores[s],s))
    if len(ordered)<top_k:return {}
    incumbents=[s for s in ordered if s in positions][:top_k]
    protected=set(incumbents[:max(0,len(incumbents)-n_drop)])
    additions=[s for s in ordered if s not in protected][:top_k-len(protected)]
    return dict.fromkeys(sorted(protected.union(additions)),gross/top_k)
