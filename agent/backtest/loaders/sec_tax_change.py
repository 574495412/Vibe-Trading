"""Direct quarterly income-tax quarters for a local source-formula adaptation.

This is a local literal total income-tax expense/benefit adapter,not Compustat TXTQ or account-return math.
Existing native quarterly selection owns the latest-known/age convention.
"""
from collections import defaultdict
import pandas as pd
from backtest.loaders.sec_quarterly_revenue import FORMS, _number, select_revenue_snapshot

TAG='IncomeTaxExpenseBenefit'


def quarterly_tax_records(metadata,gaap):
    indexed=defaultdict(list)
    for unit,rows in gaap.get(TAG,{}).get('units',{}).items():
        for fact in rows:indexed[fact.get('accn')].append(dict(fact,unit=unit,tag=TAG))
    result=[];seen=set()
    for item in metadata:
        form=item.get('form')
        if form not in FORMS or not item.get('reportDate'):continue
        accession=item['accessionNumber']
        if accession in seen:raise ValueError('Unique original accession metadata required')
        seen.add(accession);end=pd.Timestamp(item['reportDate'])
        if pd.isna(end)or end.tzinfo is not None:raise ValueError('Exact fiscal report date required')
        direct=[]
        for row in indexed[accession]:
            if not row.get('start')or not row.get('end'):continue
            start=pd.Timestamp(row['start']);finish=pd.Timestamp(row['end'])
            if finish==end and 75<=(end-start).days+1<=105:direct.append(row)
        # A 10-Q establishes a new quarter even when the literal field is absent.
        # A 10-K with no directly reported selected quarter does not invent Q4.
        if form in {'10-K','10-K/A'}and not direct:continue
        known=pd.Timestamp(item.get('acceptanceDateTime'))
        if pd.isna(known)or known.tzinfo is None:raise ValueError('Explicit SEC acceptance timezone required')
        if not item.get('filingDate'):raise ValueError('Explicit filing date required')
        known=known.tz_convert('UTC')+pd.Timedelta(hours=1)
        if known.date()<end.date():raise ValueError('Quarter must end before source acceptance')
        usd=[row for row in direct if row['unit']=='USD']
        choices={(row['start'],row['end'],_number(row.get('val')))for row in usd}
        invalid=any(row.get('filed')!=item['filingDate']or row.get('form')!=form
                    or _number(row.get('val'))is None for row in usd)
        value=None;start=None;reason='missing_direct_quarter_tax'if not direct else'wrong_unit_or_conflicting_quarter_tax'
        if len(choices)==1 and not invalid:
            start,_,number=next(iter(choices))
            if number is not None:
                value=str(number);reason=None
        result.append(dict(accession=accession,form=form,filed=item['filingDate'],
            period_end=str(end.date()),start=start,available_at=known.isoformat(),
            value=value,status='AVAILABLE'if value is not None else'UNKNOWN',reason=reason,
            source_tag=TAG,source_rows=usd))
    return sorted(result,key=lambda r:(r['period_end'],r['available_at'],r['accession']))


def select_tax_snapshot(records,asof,*,max_age_days=183):
    return select_revenue_snapshot(records,asof,max_age_days=max_age_days)


def index_annual_asset_facts(companyfacts):
    index={}
    for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get('Assets',{}).get('units',{}).items():
        for row in rows:index.setdefault((row.get('accn'),row.get('end'),row.get('form')),[]).append(dict(row,unit=unit,tag='Assets'))
    return index


def selected_annual_assets_snapshot(selected,index,*,asof,max_age_days=550):
    """Literal USD point assets in the already native-selected annual identity."""
    from datetime import date
    import math
    from backtest.loaders.annual_filing_inputs import _clock
    now=_clock(asof);out=dict(status='UNKNOWN',reason='no_selected_annual',value=None,source_rows=[])
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual age required')
    if not selected.get('accession'):return out
    out.update({k:selected[k]for k in ['accession','period_end','filed','form','available_at']})
    if (_clock(selected['available_at'])>now or now-_clock(selected['available_at'])>pd.Timedelta(days=max_age_days)
        or selected['form']not in {'10-K','10-K/A'}or selected['period_end']>str(now.date())or selected['filed']>str(now.date())):
        return dict(out,reason='unsupported_or_unavailable_selected_annual')
    visible=[]
    for row in index.get((selected['accession'],selected['period_end'],selected['form']),[]):
        try:
            if row.get('filed')and date.fromisoformat(row['filed'])<=now.date():visible.append(row)
        except(TypeError,ValueError):continue
    points=[r for r in visible if r.get('start')is None];usd=[r for r in points if r['unit']=='USD'];out['source_rows']=usd
    if not visible:return dict(out,reason='missing_annual_assets')
    if not points:return dict(out,reason='not_point_assets')
    if not usd:return dict(out,reason='wrong_assets_unit')
    values=[_number(r.get('val'))for r in usd]
    if any(v is None or r['filed']!=selected['filed']for r,v in zip(usd,values,strict=True)):
        return dict(out,reason='invalid_assets_or_filing_date')
    if len(set(values))!=1:return dict(out,reason='conflicting_assets')
    value=values[0]
    try:valid=value>=0 and math.isfinite(float(value))and not(float(value)==0 and value!=0)
    except(OverflowError,ValueError):valid=False
    if not valid:return dict(out,reason='negative_or_unrepresentable_assets')
    return dict(out,status='KNOWN_ANNUAL_ASSETS',reason='same_selected_annual_point_assets',value=str(value))


def calendar_tax_change_inputs(taxes,assets,period_ends,decisions):
    """Complete monthly grid,exact12month lag,330..400day quarter-end spacing."""
    import numpy as np
    import exchange_calendars as xcals
    for frame in [taxes,assets,period_ends]:
        if (not isinstance(frame,pd.DataFrame)or frame.empty or not frame.index.equals(taxes.index)
            or not frame.columns.equals(taxes.columns)or not frame.columns.is_unique):
            raise ValueError('Exact common monthly snapshot axes required')
    index=taxes.index
    if (not isinstance(index,pd.DatetimeIndex)or index.tz is not None or not index.is_unique
        or not index.is_monotonic_increasing or not index.equals(index.normalize())):
        raise ValueError('Ordered naive monthly snapshot dates required')
    months=index.to_period('M')
    if not months.equals(pd.period_range(months[0],months[-1],freq='M')):
        raise ValueError('Complete uncompressed monthly grid required')
    cal=xcals.get_calendar('XNYS',start=months[0].start_time-pd.Timedelta(days=7),end=months[-1].end_time.normalize()+pd.Timedelta(days=7))
    expected=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in months])
    if not index.equals(expected)or not isinstance(decisions,pd.DatetimeIndex)or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(index).all():
        raise ValueError('Actual completed XNYS month ends required')
    def take(frame,lag):
        source=frame.copy();source.index=months;result=source.reindex(decisions.to_period('M')-lag);result.index=decisions
        return result
    current,prior,old_assets=take(taxes,0),take(taxes,12),take(assets,12)
    ends,old_ends=take(period_ends,0),take(period_ends,12)
    a=pd.to_datetime(ends.to_numpy().ravel(),errors='coerce');b=pd.to_datetime(old_ends.to_numpy().ravel(),errors='coerce')
    spacing=(a-b).days.to_numpy().reshape(ends.shape)
    prior_decisions=pd.Series(index.to_numpy(),index=months).reindex(decisions.to_period('M')-12).to_numpy()
    clocks=(a.to_numpy().reshape(ends.shape)<=decisions.to_numpy()[:,None])&(b.to_numpy().reshape(ends.shape)<=prior_decisions[:,None])
    identity=pd.DataFrame((spacing>=330)&(spacing<=400)&clocks,index=decisions,columns=taxes.columns)
    fields={'fund:quarter_tax_current':current.where(identity),'fund:quarter_tax_lag12m':prior.where(identity),
            'fund:annual_assets_lag12m':old_assets.where(identity)}
    return dict(panel=fields,quarter_year_spacing_clear=identity,quarter_end_spacing_days=pd.DataFrame(spacing,index=decisions,columns=taxes.columns))
