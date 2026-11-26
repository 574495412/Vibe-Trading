"""Native completed-window admission for source MarkovRegression market state."""
import copy
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.yahoo_client import _parse_chart
from backtest.loaders.yahoo_loader import _rows_to_frame
from src.quantlib.markov_regime import markov_endpoint


def markov_adjusted_spy_source(payload,*,source_sha256,end_session):
    if not isinstance(source_sha256,str) or len(source_sha256)!=64:
        raise ValueError('Explicit source byte hash required')
    end=pd.Timestamp(end_session)
    if end.tz is not None or end!=end.normalize():raise ValueError('Naive completed session label required')
    results=payload.get('chart',{}).get('result',[])
    if len(results)!=1:raise ValueError('One exact Yahoo SPY source required')
    source=results[0];meta=source.get('meta',{})
    if meta.get('symbol')!='SPY' or meta.get('currency')!='USD' or meta.get('instrumentType')!='ETF':
        raise ValueError('Explicit USD SPY ETF identity required')
    stamps=source.get('timestamp',[])
    indices=[i for i,stamp in enumerate(stamps)if pd.Timestamp(stamp,unit='s',tz='UTC').tz_convert('America/New_York').tz_localize(None).normalize()<=end]
    if not indices or indices!=list(range(len(indices))):raise ValueError('Chronological source prefix required')
    clipped=copy.deepcopy(payload);result=clipped['chart']['result'][0];result['timestamp']=[stamps[i]for i in indices]
    for group in ['quote','adjclose']:
        parts=result.get('indicators',{}).get(group,[])
        if len(parts)!=1:raise ValueError('Explicit quote and adjusted close required')
        for key,array in parts[0].items():
            if not isinstance(array,list) or len(array)!=len(stamps):raise ValueError('Aligned source quote arrays required')
            parts[0][key]=[array[i]for i in indices]
    adj=result['indicators']['adjclose'][0].get('adjclose',[])
    if len(adj)!=len(indices) or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not np.isfinite(v) or v<=0 for v in adj):
        raise ValueError('Observed adjusted closes required;no raw fallback')
    rows,currency=_parse_chart(clipped,'SPY',price_basis='dividend_adjusted')
    frame=_rows_to_frame(rows,'1990-01-01',str(end.date()),'1D')
    cal=xcals.get_calendar('XNYS',start=str(frame.index[0].date()),end=str(end.date()))
    expected=cal.sessions_in_range(frame.index[0],end)
    if not frame.index.equals(expected) or currency!='USD':raise ValueError('Complete unique XNYS adjusted-SPY grid required')
    return dict(close=frame.close,source_sha256=source_sha256,price_basis='Yahoo native dividend_adjusted signal only',
        available_model='Completed close plus1h NewYork;historical firstseen uncertified')


def markov_regimes_at_open(close,executions):
    if not isinstance(executions,pd.DatetimeIndex) or executions.empty or executions.tz is not None or not executions.is_unique or not executions.is_monotonic_increasing:
        raise ValueError('Ordered unique naive execution sessions required')
    calendar_end=max(close.index[-1],executions[-1])
    cal=xcals.get_calendar('XNYS',start=str(close.index[0].date()),end=str(calendar_end.date()))
    last_known=cal.previous_session(executions[-1])
    close=close.loc[:last_known]
    if not close.index.equals(cal.sessions_in_range(close.index[0],last_known)):
        raise ValueError('Complete source sessions required')
    records=[]
    for day in executions:
        prior=cal.previous_session(day)
        if prior not in close.index:raise ValueError('Exact preceding completed source session required')
        window=close.loc[:prior].iloc[-756:]
        record=markov_endpoint(window)
        available=cal.session_close(prior)+pd.Timedelta(hours=1)
        if available>cal.session_open(day):raise ValueError('Source not known before execution open')
        record.update(execution=str(day.date()),source_session=str(prior.date()),available_at=available.isoformat())
        records.append(record)
    return records
