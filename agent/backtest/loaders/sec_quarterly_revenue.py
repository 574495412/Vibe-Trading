"""Native same-filing quarterly revenue/basic-weighted-share inputs.

Current companyfacts plus original acceptance clocks are conditional historical
inputs,not authenticated historical API vintages. No return or portfolio math.
"""
from collections import defaultdict
from decimal import Decimal,InvalidOperation

import pandas as pd

REVENUE_TAGS=('Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet')
SHARE_TAG='WeightedAverageNumberOfSharesOutstandingBasic'
FORMS={'10-Q','10-Q/A','10-K','10-K/A'}


def _number(value):
    if isinstance(value,bool):return None
    try:
        number=Decimal(str(value))
        return number if number.is_finite() else None
    except (ValueError,InvalidOperation):return None


def quarterly_revenue_records(metadata,gaap):
    """10-Qmissing fields invalidate;annuals without directQ4keep older quarter.

    A directQ4field with a missing partner is a known incomplete new quarter,
    so it invalidates older values. Weighted-average shares may be fractional;
    they are not point shares,market capitalization or legal entitlements.
    """
    indexed=defaultdict(list)
    for name,tags,unit in [('revenue',REVENUE_TAGS,'USD'),('shares',(SHARE_TAG,),'shares')]:
        for tag in tags:
            for fact in gaap.get(tag,{}).get('units',{}).get(unit,[]):
                indexed[name,fact.get('accn')].append(dict(fact,tag=tag,unit=unit))
    result=[];seen=set()
    for m in metadata:
        if m.get('form') not in FORMS or not m.get('reportDate'):continue
        accession=m['accessionNumber']
        if accession in seen:raise ValueError('Unique original accession metadata required')
        seen.add(accession);end=pd.Timestamp(m['reportDate']);fields={};has_direct=False
        for name in ['revenue','shares']:
            rows=[]
            for fact in indexed[name,accession]:
                if not fact.get('start') or pd.Timestamp(fact.get('end'))!=end:continue
                if 75<=(end-pd.Timestamp(fact['start'])).days+1<=105:rows.append(fact)
            has_direct |= bool(rows)
            choices={(f['start'],f['end'],_number(f.get('val'))) for f in rows}
            invalid=any(f.get('filed')!=m.get('filingDate') or f.get('form')!=m['form'] or _number(f.get('val')) is None for f in rows)
            if len(choices)==1 and not invalid:
                start,_,value=next(iter(choices))
                fields[name]=dict(status='KNOWN',start=start,end=str(end.date()),value=str(value),source_rows=rows)
            else:fields[name]=dict(status='UNKNOWN',reason='missing' if not rows else 'conflict_or_invalid',source_rows=rows)
        if m['form'] in {'10-K','10-K/A'} and not has_direct:continue
        available=pd.Timestamp(m.get('acceptanceDateTime'))
        if pd.isna(available) or available.tzinfo is None:raise ValueError('Explicit SEC acceptance timezone required')
        available=available.tz_convert('UTC')+pd.Timedelta(hours=1)
        revenue,shares=fields['revenue'],fields['shares'];value=None;reason='missing_or_conflicting_pair'
        if revenue['status']==shares['status']=='KNOWN':
            if revenue['start']!=shares['start']:reason='mismatched_quarter_start'
            elif Decimal(shares['value'])<=0:reason='nonpositive_weighted_shares'
            else:value=str(Decimal(revenue['value'])/Decimal(shares['value']));reason=None
        starts=[f['start'] for f in fields.values() if f['status']=='KNOWN']
        result.append(dict(accession=accession,form=m['form'],filed=m['filingDate'],period_end=str(end.date()),start=min(starts) if starts else None,available_at=available.isoformat(),value=value,status='AVAILABLE' if value is not None else 'UNKNOWN',reason=reason,fields=fields))
    return sorted(result,key=lambda r:(r['period_end'],r['available_at'],r['accession']))


def select_revenue_snapshot(records,asof,*,max_age_days=183):
    now=pd.Timestamp(asof)
    if pd.isna(now) or now.tzinfo is None or type(max_age_days) is not int or max_age_days<1:raise ValueError('Known decision clock and positive age required')
    known=[r for r in records if pd.Timestamp(r['available_at'])<=now and pd.Timestamp(r['period_end']).date()<=now.date()]
    if not known:return dict(status='NO_KNOWN_QUARTER',value=None)
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    result={k:v for k,v in selected.items() if k!='fields'}
    if (now.date()-pd.Timestamp(result['period_end']).date()).days>max_age_days:result.update(status='STALE',value=None,reason='stale_quarter')
    return result
