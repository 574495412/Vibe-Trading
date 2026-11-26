"""Strict reported two-year capex comparison from one selected annual filing.

No PPE-change proxy, monthly carry, stock selection or account simulation.
Comparative fiscal periods are chained by exact end/start boundaries, not by
subtracting 24 calendar months. Historical CompanyFacts vintages and first-seen
are not certified by the filing metadata or this validation.
"""
from datetime import date,timedelta
import math

import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock,_number

TAG='PaymentsToAcquirePropertyPlantAndEquipment'


def index_reported_capex_facts(companyfacts):
    index={}
    for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get(TAG,{}).get('units',{}).items():
        for row in rows:
            key=(row.get('accn'),row.get('start'),row.get('end'),row.get('form'))
            index.setdefault(key,[]).append(dict(row,unit=unit,tag=TAG))
    return index


def _annual_period(start,end):
    try:return 330<=(date.fromisoformat(end)-date.fromisoformat(start)).days+1<=400
    except (TypeError,ValueError):return False


def _visible(rows,asof):
    result=[]
    for row in rows:
        try:
            if row.get('filed') and date.fromisoformat(row['filed'])<=asof.date():result.append(row)
        except (ValueError,TypeError):continue
    return result


def _field(rows,asof,start,end):
    visible=_visible(rows,asof);usd=[r for r in visible if r['unit']=='USD']
    values=[_number(r.get('val'))for r in usd]
    status='missing'if not visible else'wrong_unit'if not usd else'known'
    if usd and any(v is None for v in values):status='invalid_value'
    elif len(set(values))>1:status='conflict'
    value=values[0]if status=='known'else None
    if value is not None:
        if value<0:status,value='negative_payment',None
        else:
            try:representable=math.isfinite(float(value))and not(float(value)==0 and value!=0)
            except (OverflowError,ValueError):representable=False
            if not representable:status,value='unrepresentable_value',None
    return dict(status=status,value=str(value)if value is not None else None,unit='USD',
        start=start,end=end,source_rows=usd)


def admit_annual_capex_growth(annual,index,*,asof,max_age_days=550):
    now=_clock(asof);out=dict(status='UNKNOWN',reason='invalid_or_unavailable_annual',fields={})
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual availability age required')
    if not isinstance(annual,dict)or not annual.get('available_at'):return out
    available=_clock(annual['available_at']);start,end=annual.get('annual_start'),annual.get('period_end')
    accession,form=annual.get('accession'),annual.get('form')
    if (available>now or now-available>pd.Timedelta(days=max_age_days)
            or annual.get('annual_start_conflict',True)or not _annual_period(start,end)
            or date.fromisoformat(end)>now.date()or not accession or form not in {'10-K','10-K/A'}):return out
    out.update(accession=accession,form=form,available_at=available.isoformat(),annual_start=start,period_end=end)
    periods=[(start,end)]
    for year in [1,2]:
        previous_end=(date.fromisoformat(periods[-1][0])-timedelta(days=1)).isoformat()
        candidates=[(s,e)for(a,s,e,f),rows in index.items()if a==accession and f==form
            and e==previous_end and _annual_period(s,e)and _visible(rows,now)]
        if len(candidates)!=1:
            out.update(reason='missing_or_ambiguous_lag'+str(year)+'_annual_period',periods=periods,
                candidate_periods=candidates);return out
        periods.append(candidates[0])
    out['periods']=periods
    for name,(start,end)in zip(['current','lag1','lag2'],periods,strict=True):
        out['fields'][name]=_field(index.get((accession,start,end,form),[]),now,start,end)
    if not all(r['status']=='known'for r in out['fields'].values()):
        out['reason']='missing_or_conflicting_reported_capex';return out
    if _number(out['fields']['lag2']['value'])<=0:
        out['reason']='nonpositive_lag2_capex';return out
    out.update(status='KNOWN_REPORTED_CAPEX',reason='same_accession_three_consecutive_annual_periods')
    return out
