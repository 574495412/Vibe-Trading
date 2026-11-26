"""Local same-selected-annual SEC inputs for source gross profitability."""
from collections import defaultdict
from datetime import date
import math,re

import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock
from backtest.loaders.sec_quarterly_revenue import _number,REVENUE_TAGS
from backtest.loaders._fundamental_schema import SEC_CONCEPT_MAP
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings


def index_annual_gross_profit_facts(companyfacts):
    """Index original fields/aliases without deriving sales or cost from profit."""
    result=defaultdict(list);gaap=companyfacts.get('facts',{}).get('us-gaap',{})
    for field,tags in [('sales',REVENUE_TAGS),('cogs',tuple(SEC_CONCEPT_MAP['cogs'])),('assets',('Assets',))]:
        for tag in tags:
            for unit,rows in gaap.get(tag,{}).get('units',{}).items():
                for row in rows:
                    result[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,tag=tag,unit=unit))
    return dict(result)


def annual_gross_profit_snapshot(filings,index,*,asof,max_age_days=550):
    """Latest known annual identity, exact current interval, independent fields.

    SG&A and net income are irrelevant and cannot veto the fiscal interval.
    No latest-missing fallback, missing cost zero, literal-GrossProfit rescue,
    comparative-year substitution or reconstruction of unreported components.
    """
    now=_clock(asof)
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive age required')
    output=dict(status='UNKNOWN',reason='no_known_annual',sales=None,cogs=None,assets=None,fields={})
    known=[r for r in filings if _clock(r['available_at'])<=now
        and r['period_end']<=str(now.date())and r['filed']<=str(now.date())]
    if not known:return output
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    output.update(selected)
    if now-_clock(selected['available_at'])>pd.Timedelta(days=max_age_days):return dict(output,reason='stale_latest_annual')
    if selected['form']not in {'10-K','10-K/A'}:return dict(output,reason='unsupported_latest_annual_form')
    visible={};starts=set()
    for field in ['sales','cogs','assets']:
        rows=[]
        for raw in index.get((field,selected['accession'],selected['period_end'],selected['form']),[]):
            filed=raw.get('filed')
            if filed and date.fromisoformat(filed)>now.date():continue
            if field=='assets':
                if raw.get('start')is not None:continue
            else:
                if not raw.get('start'):continue
                duration=(date.fromisoformat(raw['end'])-date.fromisoformat(raw['start'])).days+1
                if not 330<=duration<=400:continue
                if raw['unit']=='USD':starts.add(raw['start'])
            rows.append(raw)
        visible[field]=rows
    if len(starts)!=1:return dict(output,reason='missing_or_conflicting_annual_start')
    start=next(iter(starts));output['annual_start']=start
    fields={}
    for field,rows in visible.items():
        current=[r for r in rows if r.get('start')==(None if field=='assets'else start)]
        usd=[r for r in current if r['unit']=='USD']
        state='missing'if not current else'wrong_unit'if not usd else'known'
        values=[_number(r.get('val'))for r in usd]
        if usd and any(r.get('filed')!=selected['filed']or v is None for r,v in zip(usd,values,strict=True)):
            state='invalid_value_or_filing_identity'
        elif len(set(values))>1:state='conflict'
        value=values[0]if state=='known'else None
        if value is not None:
            try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
            except (ValueError,OverflowError):valid=False
            if not valid:state,value='unrepresentable',None
        fields[field]=dict(status=state,value=str(value)if value is not None else None,source_rows=usd)
        output[field]=fields[field]['value']
    output['fields']=fields
    output['status']='KNOWN_FIELDS'if all(r['status']=='known'for r in fields.values())else'PARTIAL_OR_UNKNOWN'
    output['reason']='same_current_selected_annual_no_old_rescue'
    return output


def admitted_source_sic(header,*,issuer_cik,asof):
    """Read a dated anchored original SEC header, not current company metadata."""
    if not header or header.get('unknown_reason')is not None:return None
    if header.get('cik')!=issuer_cik or not re.fullmatch(r'\d{4}',str(header.get('sic',''))):
        raise ValueError('Exact anchored issuer and four-digit SIC required')
    if _clock(header['available_at'])>_clock(asof):return None
    return int(header['sic'])
