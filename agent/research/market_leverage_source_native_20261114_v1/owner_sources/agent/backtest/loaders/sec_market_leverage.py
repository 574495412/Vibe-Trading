"""Annual literal total liabilities for a source market-leverage predictor.

Local native extension;the existing point-field and market-proxy owners retain
their own validation. No balance-sheet identity or debt-subtag reconstruction.
"""
from datetime import date
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock
from backtest.loaders.sec_cash_productivity import _point

TAG='Liabilities'

def index_annual_liabilities(companyfacts):
    index={}
    for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get(TAG,{}).get('units',{}).items():
        for row in rows:
            index.setdefault((row.get('accn'),row.get('end'),row.get('form')),[]).append(dict(row,unit=unit,tag=TAG))
    return index

def admit_annual_liabilities(annual,index,*,asof,max_age_days=550):
    now=_clock(asof);out=dict(status='UNKNOWN',reason='invalid_or_unavailable_annual',field=None)
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual availability age required')
    if not isinstance(annual,dict)or not annual.get('available_at'):return out
    available=_clock(annual['available_at']);start,end=annual.get('annual_start'),annual.get('period_end')
    try:valid=330<=(date.fromisoformat(end)-date.fromisoformat(start)).days+1<=400 and date.fromisoformat(end)<=now.date()
    except (TypeError,ValueError):valid=False
    accn,form=annual.get('accession'),annual.get('form')
    if (not valid or available>now or now-available>pd.Timedelta(days=max_age_days)
            or annual.get('annual_start_conflict',True)or not accn or form not in {'10-K','10-K/A'}):return out
    field=_point(index.get((accn,end,form),[]),now)
    out.update(accession=accn,form=form,annual_start=start,period_end=end,available_at=available.isoformat(),field=field)
    if field['status']!='known':out['reason']='missing_or_invalid_literal_total_liabilities';return out
    out.update(status='KNOWN_REPORTED_LIABILITIES',reason='same_selected_filing_USD_total_liabilities',value=field['value'],original_companyfacts_vintage_certified=False)
    return out
