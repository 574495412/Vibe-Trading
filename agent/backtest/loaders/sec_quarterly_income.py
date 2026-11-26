"""Direct parent continuing-income quarters for a local source-formula adaptation.

This is not Compustat IBQ, EPS, quarterly synthesis or account-return math.
Existing native quarterly selection owns the latest-known/age convention.
"""
from collections import defaultdict
import pandas as pd
from backtest.loaders.sec_quarterly_revenue import FORMS, _number, select_revenue_snapshot

TAG='IncomeLossFromContinuingOperations'


def quarterly_parent_income_records(metadata,gaap):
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
        value=None;start=None;reason='missing_direct_parent_income'if not direct else'wrong_unit_or_conflicting_parent_income'
        if len(choices)==1 and not invalid:
            start,_,number=next(iter(choices))
            if number is not None:
                value=str(number);reason=None
        result.append(dict(accession=accession,form=form,filed=item['filingDate'],
            period_end=str(end.date()),start=start,available_at=known.isoformat(),
            value=value,status='AVAILABLE'if value is not None else'UNKNOWN',reason=reason,
            source_tag=TAG,source_rows=usd))
    return sorted(result,key=lambda r:(r['period_end'],r['available_at'],r['accession']))


def select_parent_income_snapshot(records,asof,*,max_age_days=183):
    return select_revenue_snapshot(records,asof,max_age_days=max_age_days)
