"""Strict annual USD assets and cash plus short-term investments admission.

This local input extension reads one selected annual filing. It does not select
filings, infer missing investments as zero, estimate market equity or trade.
"""
from datetime import date
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock,_number

TAGS=('Assets','CashCashEquivalentsAndShortTermInvestments',
      'CashAndCashEquivalentsAtCarryingValue','ShortTermInvestments')

def index_cash_productivity_facts(companyfacts):
    index={}
    for tag in TAGS:
        for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).items():
            for row in rows:
                key=(row.get('accn'),row.get('end'),row.get('form'),tag)
                index.setdefault(key,[]).append(dict(row,unit=unit,tag=tag))
    return index

def _visible(rows,now):
    out=[]
    for row in rows:
        try:
            if row.get('filed')and date.fromisoformat(row['filed'])<=now.date():out.append(row)
        except (TypeError,ValueError):continue
    return out

def _point(rows,now):
    visible=_visible(rows,now);points=[r for r in visible if r.get('start')is None]
    usd=[r for r in points if r['unit']=='USD'];values=[_number(r.get('val'))for r in usd]
    status='missing'if not visible else'not_point_fact'if not points else'wrong_unit'if not usd else'known'
    if usd and any(v is None for v in values):status='invalid_value'
    elif len(set(values))>1:status='conflict'
    value=values[0]if status=='known'else None
    if value is not None:
        if value<0:status,value='negative_value',None
        else:
            try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
            except (OverflowError,ValueError):valid=False
            if not valid:status,value='unrepresentable_value',None
    return dict(status=status,value=str(value)if value is not None else None,source_rows=usd,unit='USD')

def admit_annual_cash_productivity(annual,index,*,asof,max_age_days=550):
    now=_clock(asof);out=dict(status='UNKNOWN',reason='invalid_or_unavailable_annual',fields={})
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual availability age required')
    if not isinstance(annual,dict)or not annual.get('available_at'):return out
    available=_clock(annual['available_at']);start,end=annual.get('annual_start'),annual.get('period_end')
    try:valid_period=330<=(date.fromisoformat(end)-date.fromisoformat(start)).days+1<=400 and date.fromisoformat(end)<=now.date()
    except (TypeError,ValueError):valid_period=False
    accn,form=annual.get('accession'),annual.get('form')
    if (not valid_period or available>now or now-available>pd.Timedelta(days=max_age_days)
            or annual.get('annual_start_conflict',True)or not accn or form not in {'10-K','10-K/A'}):return out
    out.update(accession=accn,form=form,annual_start=start,period_end=end,available_at=available.isoformat())
    fields={tag:_point(index.get((accn,end,form,tag),[]),now)for tag in TAGS};out['fields']=fields
    assets=fields['Assets'];combined=fields[TAGS[1]];cash=fields[TAGS[2]];investments=fields[TAGS[3]]
    if assets['status']!='known'or _number(assets['value'])<=0:
        out['reason']='unknown_or_nonpositive_assets';return out
    amount=None
    # A present but invalid combined disclosure must not be rescued by components.
    if combined['status']!='missing':
        if combined['status']!='known':out['reason']='invalid_combined_cash_investments';return out
        amount=_number(combined['value']);out['cash_method']='literal_combined_tag'
        if cash['status']=='known'and investments['status']=='known':
            if amount!=_number(cash['value'])+_number(investments['value']):
                out['reason']='combined_components_disagree';return out
    elif cash['status']=='known'and investments['status']=='known':
        amount=_number(cash['value'])+_number(investments['value']);out['cash_method']='two_explicit_disjoint_components'
    if amount is None:out['reason']='missing_or_conflicting_cash_components';return out
    if amount<=0:out['reason']='nonpositive_cash_investments';return out
    if amount>_number(assets['value']):out['reason']='cash_investments_exceed_assets';return out
    try:finite=math.isfinite(float(amount))and float(amount)>0
    except (OverflowError,ValueError):finite=False
    if not finite:out['reason']='unrepresentable_cash_sum';return out
    out.update(status='KNOWN_REPORTED_CASH_PRODUCTIVITY_INPUTS',reason='same_selected_filing_USD_point_assets_and_cash_investments',
        assets_value=assets['value'],cash_investments_value=str(amount),market_equity_supplied=False,
        original_companyfacts_vintage_certified=False)
    return out
