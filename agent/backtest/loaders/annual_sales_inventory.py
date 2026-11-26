"""Native annual sales-flow and literal inventory-point snapshots, no returns."""
from datetime import date
import math

import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock
from backtest.loaders.annual_operating_inputs import (
    index_annual_operating_facts, index_annual_operating_filings,
    annual_operating_snapshot,
)
from backtest.loaders.sec_quarterly_revenue import _number


def index_annual_sales_inventory_facts(companyfacts):
    # Reuse the exact revenue-tag contract; SGA is not an input to this pair.
    index={key:rows for key,rows in index_annual_operating_facts(companyfacts).items() if key[0]=='sales'}
    for unit,rows in companyfacts.get('facts',{}).get('us-gaap',{}).get('InventoryNet',{}).get('units',{}).items():
        for row in rows:
            if row.get('start') is not None: continue
            key=('inventory',row.get('accn'),row.get('end'),row.get('form'))
            index.setdefault(key,[]).append(dict(row,tag='InventoryNet',unit=unit))
    return index


def annual_sales_inventory_snapshot(filings,index,*,asof,max_age_days=550):
    """Same selected annual accession/form/filed; latest missing stays unknown.

    The existing annual owner selects the latest report and validates the sales
    duration. Inventory is a point at that report's exact year-end, not a flow,
    component sum, previous-year comparative, or prior filing fallback.
    """
    sales_index={key:rows for key,rows in index.items() if key[0]=='sales'}
    base=annual_operating_snapshot(filings,sales_index,asof=asof,max_age_days=max_age_days)
    result={key:value for key,value in base.items() if key not in {'sga','fields'}}
    result['fields']={key:value for key,value in base['fields'].items() if key=='sales'}
    result['inventory']=None
    if not base.get('annual_start') or not base['fields'].get('sales'):
        return result
    now=_clock(asof)
    rows=index.get(('inventory',base['accession'],base['period_end'],base['form']),[])
    visible=[]
    for row in rows:
        try:
            if row.get('filed') and date.fromisoformat(row['filed'])>now.date(): continue
        except (TypeError,ValueError): pass
        visible.append(row)
    usd=[row for row in visible if row['unit']=='USD']
    status='missing' if not visible else 'wrong_unit' if not usd else 'known'
    numbers=[_number(row.get('val'))for row in usd]
    if usd and any(row.get('filed')!=base['filed'] or number is None for row,number in zip(usd,numbers,strict=True)):
        status='invalid_value_or_filing_date'
    elif len(set(numbers))>1: status='conflict'
    value=numbers[0] if status=='known' else None
    if value is not None:
        try: valid=math.isfinite(float(value)) and not(float(value)==0 and value!=0)
        except (ValueError,OverflowError): valid=False
        if not valid: status,value='unrepresentable',None
    result['inventory']=str(value) if value is not None else None
    result['fields']['inventory']=dict(status=status,value=result['inventory'],unit='USD',end=base['period_end'],source_rows=usd)
    result['status']='KNOWN_PAIR' if base['sales'] is not None and value is not None else 'PARTIAL_OR_UNKNOWN'
    result['reason']='same_selected_annual_sales_inventory_no_old_rescue'
    return result


def annual_sales_inventory_calendar_lags(snapshots,decisions):
    if not isinstance(snapshots,pd.DataFrame) or not {'sales','inventory'}<=set(snapshots):
        raise ValueError('Explicit sales and inventory snapshots required')
    for index in [snapshots.index,decisions]:
        if not isinstance(index,pd.DatetimeIndex) or index.tz is not None or not index.is_unique or not index.is_monotonic_increasing:
            raise ValueError('Ordered unique naive monthly snapshots and decisions required')
    months=snapshots.index.to_period('M')
    if not months.is_unique: raise ValueError('One observation per calendar month required')
    if not decisions.isin(snapshots.index).all(): raise ValueError('Exact decision snapshots required')
    source=snapshots.copy();source.index=months;output=pd.DataFrame(index=decisions)
    for field in ['sales','inventory']:
        for lag in [0,12,24]:
            output[field+('_lag'+str(lag)+'m' if lag else '')]=source[field].reindex(decisions.to_period('M')-lag).to_numpy()
    return output
