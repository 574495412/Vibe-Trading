"""Source-clock common permanent equity from explicit SEC annual disclosures.

Literal common equity is preferred. A restricted accounting identity admits
parent permanent equity only with explicitly zero issued preferred shares and
explicitly zero preferred par/stated balance in that same filing. Missing
preferred disclosures never imply zero. This is not a Compustat CEQ vintage.
"""
from datetime import date
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock,_number

COMMON='CommonStockholdersEquity'
PARENT='StockholdersEquity'
ISSUED='PreferredStockSharesIssued'
PAR='PreferredStockValue'
OPTIONAL=('PreferredStockSharesOutstanding','PreferredStockLiquidationPreferenceValue')
TAGS=(COMMON,PARENT,ISSUED,PAR)+OPTIONAL


def index_common_equity_facts(companyfacts):
    result={}
    for tag in TAGS:
        for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).items():
            for row in rows:
                key=(row.get('accn'),row.get('end'),row.get('form'),tag)
                result.setdefault(key,[]).append(dict(row,unit=unit,tag=tag))
    return result


def _point(rows,selected,now,tag):
    visible=[]
    for row in rows:
        try:
            if row.get('filed')and date.fromisoformat(row['filed'])<=now.date():visible.append(row)
        except(TypeError,ValueError):continue
    points=[r for r in visible if r.get('start')is None]
    unit='shares'if tag in {ISSUED,'PreferredStockSharesOutstanding'}else'USD'
    matching=[r for r in points if r['unit']==unit];values=[_number(r.get('val'))for r in matching]
    status='missing'if not visible else'not_point'if not points else'wrong_unit'if not matching else'known'
    if matching and any(v is None or r.get('filed')!=selected['filed']for r,v in zip(matching,values,strict=True)):
        status='invalid_value_or_filing_date'
    elif len(set(values))>1:status='conflict'
    value=values[0]if status=='known'else None
    if value is not None:
        if tag not in {COMMON,PARENT}and(value<0 or unit=='shares'and value!=int(value)):
            status,value='invalid_preferred_amount_or_share_count',None
        else:
            try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
            except(ValueError,OverflowError):valid=False
            if not valid:status,value='unrepresentable',None
    return dict(status=status,value=str(value)if value is not None else None,unit=unit,source_rows=matching)


def common_equity_snapshot(filings,index,*,asof,max_age_days=550):
    """Latest annual year/version,exact USD/share points;never prior-report rescue.

Filing metadata comes from index_annual_operating_filings. Point balances need
the exact fiscal year-end but no revenue/annual-flow start-date proxy.
"""
    now=_clock(asof)
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual age required')
    empty=dict(status='UNKNOWN',reason='no_known_annual',value=None,method=None,fields={})
    known=[r for r in filings if _clock(r['available_at'])<=now and r['period_end']<=str(now.date())and r['filed']<=str(now.date())]
    if not known:return empty
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    out=dict(empty,**selected)
    if now-_clock(selected['available_at'])>pd.Timedelta(days=max_age_days):return dict(out,reason='stale_latest_annual')
    if selected['form']not in {'10-K','10-K/A'}:return dict(out,reason='unsupported_latest_annual_form')
    fields={tag:_point(index.get((selected['accession'],selected['period_end'],selected['form'],tag),[]),selected,now,tag)for tag in TAGS}
    out['fields']=fields;direct=fields[COMMON]
    if direct['status']not in {'known','missing'}:return dict(out,reason='invalid_present_literal_common_equity')
    required=[fields[tag]for tag in [PARENT,ISSUED,PAR]]
    derived=None;zero_reason='missing_or_invalid_parent_or_preferred_disclosures'
    if all(f['status']=='known'for f in required):
        if _number(fields[ISSUED]['value'])!=0 or _number(fields[PAR]['value'])!=0:
            zero_reason='preferred_shares_or_par_nonzero_no_subtraction_proxy'
        else:
            optional_ok=all(fields[tag]['status']=='missing'or fields[tag]['status']=='known'and _number(fields[tag]['value'])==0 for tag in OPTIONAL)
            if optional_ok:derived=fields[PARENT]['value']
            else:zero_reason='contradictory_or_invalid_preferred_control'
    if direct['status']=='known':
        if derived is not None and _number(direct['value'])!=_number(derived):return dict(out,reason='literal_and_zero_preferred_identity_disagree')
        return dict(out,status='KNOWN_COMMON_EQUITY',reason='same_selected_annual_literal_common_equity',value=direct['value'],method='literal_common_equity')
    if derived is not None:
        return dict(out,status='KNOWN_COMMON_EQUITY',reason='parent_permanent_equity_and_explicit_zero_issued_preferred_and_par',
            value=derived,method='explicit_no_issued_preferred_identity')
    return dict(out,reason=zero_reason)


def common_equity_one_year_inputs(snapshots,decisions):
    """Bind current and exact12calendar-month prior completed-XNYS snapshots.

    Requires an explicit complete monthly grid. Unknown amounts remain NaN;
    there is no older report search,comparative-year shortcut or row squeeze.
    """
    import numpy as np
    import exchange_calendars as xcals
    if not isinstance(snapshots,pd.DataFrame)or snapshots.empty or not snapshots.columns.is_unique:
        raise ValueError('Explicit unique common-equity snapshot panel required')
    for index in [snapshots.index,decisions]:
        if (not isinstance(index,pd.DatetimeIndex)or index.empty or index.tz is not None
            or not index.is_unique or not index.is_monotonic_increasing or not index.equals(index.normalize())):
            raise ValueError('Ordered unique naive monthly labels required')
    months=snapshots.index.to_period('M')
    if not months.is_unique or len(months)>1 and not np.all(np.diff(months.asi8)==1):
        raise ValueError('Complete uncompressed calendar-month grid required')
    cal=xcals.get_calendar('XNYS',start=months[0].start_time-pd.Timedelta(days=7),
                          end=months[-1].end_time.normalize()+pd.Timedelta(days=7))
    expected=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in months])
    if not expected.equals(snapshots.index)or not decisions.isin(snapshots.index).all():
        raise ValueError('Exact completed XNYS month-end snapshots required')
    source=snapshots.copy();source.index=months
    current=source.reindex(decisions.to_period('M'));previous=source.reindex(decisions.to_period('M')-12)
    current.index=decisions;previous.index=decisions
    return {'fund:conditional_common_equity':current,'fund:conditional_common_equity_lag12m':previous}
