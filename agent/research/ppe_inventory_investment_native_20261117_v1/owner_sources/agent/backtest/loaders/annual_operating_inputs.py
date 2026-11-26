"""Native as-of annual sales/SGA history from cached original SEC metadata.

No comparative-year shortcut, tag proxy, missing-field carry or account math.
Current CompanyFacts still do not certify historical API first-seen vintages.
"""
from collections import defaultdict
from datetime import date
import re
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock
from backtest.loaders.sec_quarterly_revenue import _number,REVENUE_TAGS

ANNUAL_FORMS={'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}
SGA_TAG='SellingGeneralAndAdministrativeExpense'

def index_annual_operating_filings(metadata):
    """Normalize exact annual identities/clocks,retain unsupported annual forms."""
    unique={}
    for row in metadata:
        if row.get('form')not in ANNUAL_FORMS:continue
        accession=row.get('accessionNumber');period=row.get('reportDate');filed=row.get('filingDate')
        if not isinstance(accession,str)or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession):raise ValueError('Exact annual accession required')
        if any(not isinstance(d,str)or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',d)for d in [period,filed]):raise ValueError('Exact annual report/filing dates required')
        date.fromisoformat(period);date.fromisoformat(filed)
        accepted=_clock(row.get('acceptanceDateTime'));available=accepted+pd.Timedelta(hours=1)
        item=dict(accession=accession,period_end=period,filed=filed,form=row['form'],accepted_at=accepted.isoformat(),available_at=available.isoformat())
        if accession in unique and unique[accession]!=item:raise ValueError('Conflicting annual accession metadata')
        unique[accession]=item
    return sorted(unique.values(),key=lambda r:(r['period_end'],r['available_at'],r['accession']))

def index_annual_operating_facts(companyfacts):
    output=defaultdict(list);gaap=companyfacts.get('facts',{}).get('us-gaap',{})
    for field,tags in [('sales',REVENUE_TAGS),('sga',(SGA_TAG,))]:
        for tag in tags:
            for unit,rows in gaap.get(tag,{}).get('units',{}).items():
                for row in rows:
                    output[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,tag=tag,unit=unit))
    return dict(output)

def annual_operating_snapshot(filings,index,*,asof,max_age_days=550):
    """Latest fiscal period and latest known version;new missing fields invalidate.

    Exact current annual330..400day intervals,USDand filing-date identity are
    mandatory. Negative reported values remain signed;zero is measured zero.
    Sales aliases must agree,not priority-fallback. Future facts cannot poison
    a historical missing/known state. No older annual substitutes a bad latest.
    """
    now=_clock(asof)
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual age required')
    empty=dict(status='UNKNOWN',reason='no_known_annual',sales=None,sga=None,fields={})
    known=[r for r in filings if _clock(r['available_at'])<=now and r['period_end']<=str(now.date())and r['filed']<=str(now.date())]
    if not known:return empty
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    result=dict(empty,**selected)
    if now-_clock(selected['available_at'])>pd.Timedelta(days=max_age_days):return dict(result,reason='stale_latest_annual')
    if selected['form']not in {'10-K','10-K/A'}:return dict(result,reason='unsupported_latest_annual_form')
    visible={};starts=set();invalid_period=False
    for field in ['sales','sga']:
        rows=[]
        for raw in index.get((field,selected['accession'],selected['period_end'],selected['form']),[]):
            try:
                if raw.get('filed')and date.fromisoformat(raw['filed'])>now.date():continue
                if not raw.get('start'):continue
                duration=(date.fromisoformat(raw['end'])-date.fromisoformat(raw['start'])).days+1
                if not 330<=duration<=400:continue
            except (TypeError,ValueError):invalid_period=True;rows.append(raw);continue
            rows.append(raw)
            if raw['unit']=='USD':starts.add(raw['start'])
        visible[field]=rows
    if invalid_period or len(starts)!=1:return dict(result,reason='missing_or_conflicting_annual_start')
    start=next(iter(starts));result['annual_start']=start
    fields={}
    for field,rows in visible.items():
        relevant=[r for r in rows if r.get('start')==start];usd=[r for r in relevant if r['unit']=='USD']
        state='missing'if not relevant else'wrong_unit'if not usd else'known'
        numbers=[_number(r.get('val'))for r in usd]
        if usd and any(r.get('filed')!=selected['filed']or n is None for r,n in zip(usd,numbers,strict=True)):state='invalid_value_or_filing_date'
        elif len(set(numbers))>1:state='conflict'
        value=numbers[0]if state=='known'else None
        if value is not None:
            try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
            except (ValueError,OverflowError):valid=False
            if not valid:state,value='unrepresentable',None
        fields[field]=dict(status=state,value=str(value)if value is not None else None,unit='USD',source_rows=usd)
        result[field]=fields[field]['value']
    result['fields']=fields
    result['status']='KNOWN_PAIR'if all(r['status']=='known'for r in fields.values())else'PARTIAL_OR_UNKNOWN'
    result['reason']='same_selected_annual_fields_no_old_rescue';return result

def annual_operating_calendar_lags(snapshots,decisions):
    """Bind exact month ordinals,never positional row lags or fiscal comparatives."""
    if not isinstance(snapshots,pd.DataFrame)or not {'sales','sga'}<=set(snapshots):raise ValueError('Explicit annual operating snapshots required')
    if not isinstance(snapshots.index,pd.DatetimeIndex)or snapshots.index.tz is not None or not snapshots.index.is_unique or not snapshots.index.is_monotonic_increasing:raise ValueError('Ordered unique naive monthly snapshots required')
    months=snapshots.index.to_period('M')
    if not months.is_unique:raise ValueError('One observation per calendar month required')
    if not isinstance(decisions,pd.DatetimeIndex)or decisions.tz is not None or not decisions.is_unique or not decisions.is_monotonic_increasing:raise ValueError('Ordered unique decision labels required')
    if not decisions.isin(snapshots.index).all():raise ValueError('Exact decision snapshots required')
    source=snapshots.copy();source.index=months;output=pd.DataFrame(index=decisions)
    for field in ['sales','sga']:
        for lag in [0,12,24]:
            values=source[field].reindex(decisions.to_period('M')-lag)
            output[field+('_lag'+str(lag)+'m'if lag else '')]=values.to_numpy()
    return output
