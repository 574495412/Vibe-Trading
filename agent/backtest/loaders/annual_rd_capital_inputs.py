"""Local as-of R&D/assets snapshots and exact calendar-year input lags.

Unlike a current-filing comparative history, every lag is a separately dated
annual disclosure snapshot. No missing R&D is treated as zero.
"""
from collections import defaultdict
from datetime import date
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock
from backtest.loaders.sec_quarterly_revenue import _number
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings


def index_rd_capital_facts(companyfacts):
    result=defaultdict(list)
    gaap=companyfacts.get('facts',{}).get('us-gaap',{})
    for field,tag in [('rd','ResearchAndDevelopmentExpense'),('assets','Assets')]:
        for unit,rows in gaap.get(tag,{}).get('units',{}).items():
            for row in rows:
                result[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,tag=tag,unit=unit))
    return dict(result)


def rd_capital_snapshot(filings,index,*,asof):
    now=_clock(asof)
    result=dict(status='UNKNOWN',reason='no_known_annual',rd=None,assets=None,fields={})
    known=[r for r in filings if _clock(r['available_at'])<=now and r['period_end']<=str(now.date())and r['filed']<=str(now.date())]
    if not known:return result
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    result.update(selected)
    if now-_clock(selected['available_at'])>pd.Timedelta(days=550):return dict(result,reason='stale_latest_annual')
    if selected['form']not in {'10-K','10-K/A'}:return dict(result,reason='unsupported_latest_annual_form')
    visible={};starts=set()
    for field in ['rd','assets']:
        rows=[]
        for raw in index.get((field,selected['accession'],selected['period_end'],selected['form']),[]):
            if raw.get('filed')and date.fromisoformat(raw['filed'])>now.date():continue
            if field=='assets':
                if raw.get('start')is not None:continue
            else:
                if not raw.get('start'):continue
                duration=(date.fromisoformat(raw['end'])-date.fromisoformat(raw['start'])).days+1
                if not 330<=duration<=400:continue
                if raw['unit']=='USD':starts.add(raw['start'])
            rows.append(raw)
        visible[field]=rows
    if len(starts)>1:return dict(result,reason='conflicting_rd_annual_start')
    start=next(iter(starts))if starts else None
    result['annual_start']=start
    fields={}
    for field,rows in visible.items():
        usd=[r for r in rows if r['unit']=='USD']
        state='missing'if not rows else'wrong_unit'if not usd else'known'
        numbers=[_number(r.get('val'))for r in usd]
        if usd and any(r.get('filed')!=selected['filed']or n is None for r,n in zip(usd,numbers,strict=True)):state='invalid_value_or_filing_date'
        elif len(set(numbers))>1:state='conflict'
        number=numbers[0]if state=='known'else None
        if number is not None:
            try:valid=math.isfinite(float(number))and not(float(number)==0 and number!=0)
            except (ValueError,OverflowError):valid=False
            if not valid:state,number='unrepresentable',None
        fields[field]=dict(status=state,value=str(number)if number is not None else None,source_rows=usd)
        result[field]=fields[field]['value']
    result['fields']=fields
    result['status']='KNOWN_FIELDS'if all(x['status']=='known'for x in fields.values())else'PARTIAL_OR_UNKNOWN'
    result['reason']='same_selected_annual_rd_assets_no_old_rescue'
    return result


def rd_capital_calendar_lags(snapshots,decisions):
    if not isinstance(snapshots,pd.DataFrame)or not {'rd','assets'}<=set(snapshots):raise ValueError('Explicit native R&D/assets snapshots required')
    if not isinstance(snapshots.index,pd.DatetimeIndex)or snapshots.index.tz is not None or not snapshots.index.is_unique or not snapshots.index.is_monotonic_increasing:raise ValueError('Ordered unique naive monthly snapshots required')
    months=snapshots.index.to_period('M')
    if not months.is_unique:raise ValueError('Exactly one snapshot per month required')
    if not isinstance(decisions,pd.DatetimeIndex)or decisions.tz is not None or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(snapshots.index).all():raise ValueError('Exact ordered decision snapshots required')
    source=snapshots.copy();source.index=months
    output=pd.DataFrame(index=decisions)
    for lag in [0,12,24,36,48]:
        output['rd'+('_lag'+str(lag)+'m'if lag else '')]=source.rd.reindex(decisions.to_period('M')-lag).to_numpy()
    output['assets']=source.assets.reindex(decisions.to_period('M')).to_numpy()
    return output
