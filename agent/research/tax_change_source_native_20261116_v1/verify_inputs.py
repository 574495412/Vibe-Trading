"""Independent raw fact/identity/snapshot/lag verification;no native selectors."""
from collections import defaultdict
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
import math

import numpy as np
import pandas as pd

from common import HERE,read,save,sha,panel
from research.reported_shares_inputs_20261105_v1.build import filings


def number(value):
    if isinstance(value,bool):return None
    try:value=Decimal(str(value))
    except(InvalidOperation,ValueError):return None
    return value if value.is_finite()else None


def raw_quarters(metadata,gaap):
    lookup=defaultdict(list)
    for unit,rows in gaap.get('IncomeTaxExpenseBenefit',{}).get('units',{}).items():
        for r in rows:lookup[r.get('accn')].append(dict(r,unit=unit,tag='IncomeTaxExpenseBenefit'))
    records=[]
    for m in metadata:
        if m['form']not in {'10-Q','10-Q/A','10-K','10-K/A'}or not m.get('reportDate'):continue
        end=date.fromisoformat(m['reportDate']);direct=[]
        for r in lookup[m['accessionNumber']]:
            if r.get('start')and r.get('end')==m['reportDate']:
                if 75<=(end-date.fromisoformat(r['start'])).days+1<=105:direct.append(r)
        if m['form']in {'10-K','10-K/A'}and not direct:continue
        rows=[r for r in direct if r['unit']=='USD']
        values={(r['start'],r['end'],number(r.get('val')))for r in rows}
        valid=(len(values)==1 and all(number(r.get('val'))is not None and r.get('filed')==m['filingDate']and r.get('form')==m['form']for r in rows))
        if valid:
            start,_,value=next(iter(values));valid=value is not None
        else:start=value=None
        records.append(dict(accession=m['accessionNumber'],form=m['form'],filed=m['filingDate'],
            period_end=m['reportDate'],start=start,available_at=(pd.Timestamp(m['acceptanceDateTime']).tz_convert('UTC')+pd.Timedelta(hours=1)).isoformat(),
            value=str(value)if valid else None,status='AVAILABLE'if valid else'UNKNOWN',
            reason=None if valid else'missing_direct_quarter_tax'if not direct else'wrong_unit_or_conflicting_quarter_tax',
            source_tag='IncomeTaxExpenseBenefit',source_rows=rows))
    return sorted(records,key=lambda r:(r['period_end'],r['available_at'],r['accession']))


def selected_quarter(records,clock):
    visible=[r for r in records if pd.Timestamp(r['available_at'])<=clock and date.fromisoformat(r['period_end'])<=clock.date()]
    if not visible:return dict(status='NO_KNOWN_QUARTER',value=None)
    chosen=dict(max(visible,key=lambda r:(r['period_end'],r['available_at'],r['accession'])))
    if (clock.date()-date.fromisoformat(chosen['period_end'])).days>183:chosen.update(status='STALE',value=None,reason='stale_quarter')
    return chosen


def asset_value(selected,lookup,clock):
    if not selected.get('accession'):return None
    if (pd.Timestamp(selected['available_at'])>clock or clock-pd.Timestamp(selected['available_at'])>pd.Timedelta(days=550)
        or selected['form']not in {'10-K','10-K/A'}or selected['period_end']>str(clock.date())or selected['filed']>str(clock.date())):return None
    rows=lookup.get((selected['accession'],selected['period_end'],selected['form']),[])
    rows=[r for r in rows if r.get('filed')and date.fromisoformat(r['filed'])<=clock.date()and r.get('start')is None and r['unit']=='USD']
    if not rows:return None
    values=[number(r.get('val'))for r in rows]
    if any(v is None or r['filed']!=selected['filed']for r,v in zip(rows,values,strict=True))or len(set(values))!=1:return None
    result=values[0]
    try:valid=result>=0 and math.isfinite(float(result))and not(float(result)==0 and result!=0)
    except(OverflowError,ValueError):valid=False
    return float(result)if valid else None


def main():
    out=HERE/'runtime';p=read(HERE/'protocol.json');tax=panel(out/'monthly_tax.csv');assets=panel(out/'monthly_assets.csv')
    ends=pd.read_csv(out/'monthly_quarter_ends.csv',index_col=0);base=panel(p['inputs']['baseline']);raw=panel(out/'raw.csv')
    totals=dict(issuers=0,quarter_records=0,snapshot_pairs=0,asset_point_rows=0)
    source_hashes={}
    prior=HERE.parent/'book_equity_growth_native_20261116_v1/runtime/analysis/issuers'
    for file in sorted((out/'issuers').glob('*.json')):
        item=read(file);cik=item['cik'];root=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        metadata=filings(root,source_hashes);facts_path=root/'companyfacts.json';facts=read(facts_path)
        assert sha(facts_path)==read(facts_path.with_name(facts_path.name+'.receipt.json'))['sha256']
        gaap=facts['facts'].get('us-gaap',{});records=raw_quarters(metadata,gaap)
        assert records==item['records'];totals['quarter_records']+=len(records)
        lookup=defaultdict(list)
        for unit,rows in gaap.get('Assets',{}).get('units',{}).items():
            for r in rows:lookup[(r.get('accn'),r.get('end'),r.get('form'))].append(dict(r,unit=unit));totals['asset_point_rows']+=1
        annual=read(prior/file.name);selected={(r['symbol'],r['decision']):annual['proofs'][r['proof_sha256']]for r in annual['states']}
        for state in item['states']:
            clock=pd.Timestamp(state['asof']);day=pd.Timestamp(state['decision']);symbol=state['symbol']
            expected=selected_quarter(records,clock);observed=item['proofs'][state['tax_proof']]
            assert expected==observed
            value=float(expected['value'])if expected.get('value')is not None else np.nan
            if not math.isfinite(value):value=np.nan
            actual=tax.at[day,symbol];assert (pd.isna(value)and pd.isna(actual))or value==actual
            reported=expected.get('period_end');stored=ends.at[state['decision'],symbol]
            assert (reported is None and pd.isna(stored))or reported==stored
            avalue=asset_value(selected[(symbol,state['decision'])],lookup,clock)
            actual=assets.at[day,symbol]
            assert (avalue is None and pd.isna(actual))or avalue==actual
            proof=item['proofs'][state['assets_proof']]
            assert (proof.get('value')is None and avalue is None)or float(proof['value'])==avalue
            totals['snapshot_pairs']+=1
        totals['issuers']+=1
        if totals['issuers']%100==0:print('INDEPENDENT_TAX',totals['issuers'],flush=True)
    cells=0;monthly_dates=dict(zip(tax.index.to_period('M'),tax.index,strict=True))
    tax.index=tax.index.to_period('M');assets.index=assets.index.to_period('M');ends.index=pd.PeriodIndex(ends.index,freq='M')
    for day in raw.index:
        month=day.to_period('M');past=month-12
        for symbol in raw.columns:
            a,b,c=tax.at[month,symbol],tax.at[past,symbol],assets.at[past,symbol]
            d,e=ends.at[month,symbol],ends.at[past,symbol];valid=not pd.isna(base.at[day,symbol])
            if pd.isna(d)or pd.isna(e):valid=False
            else:
                gap=(date.fromisoformat(d)-date.fromisoformat(e)).days
                original_past=monthly_dates[past].date()
                # Snapshot knowledge was checked at exact actual venue clocks above.
                valid=valid and 330<=gap<=400 and date.fromisoformat(d)<=day.date()and date.fromisoformat(e)<=original_past
            valid=valid and np.isfinite([a,b,c]).all()and c>0
            expected=(a-b)/c if valid else np.nan;observed=raw.at[day,symbol]
            assert (pd.isna(expected)and pd.isna(observed))or expected==observed
            cells+=1
    assert totals['snapshot_pairs']==26730 and cells==20790
    save(HERE/'independent_input_verification.json',dict(**totals,factor_cells_checked=cells,
        raw_factor_values_and_missingness_exact=True,native_tax_asset_selector_functions_called=0,
        source_direction_and_12calendar_month_lags_retained=True,goal_complete=False))
    print('INPUTS_VERIFIED',totals,cells,flush=True)


if __name__=='__main__':main()
