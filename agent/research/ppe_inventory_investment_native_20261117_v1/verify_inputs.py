"""Independent original metadata/point and Decimal lag audit; no native selectors."""
from collections import defaultdict
from datetime import date
from decimal import Decimal,InvalidOperation
from pathlib import Path
import hashlib,json,math
import numpy as np
import pandas as pd
from common import HERE,read,save,sha,panel

TAGS={'gross_ppe':'PropertyPlantAndEquipmentGross','inventory':'InventoryNet','assets':'Assets'}
FORMS={'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}

def number(value):
 try:x=Decimal(str(value))
 except (ValueError,InvalidOperation):return None
 return x if x.is_finite()else None


def main():
 assert not(HERE/'independent_input_verification.json').exists()
 p=read(HERE/'protocol.json');out=HERE/'runtime';source=read(out/'source_dependencies.json')
 for path,h in source.items():assert sha(path)==h,path
 base=panel(p['inputs']['baseline']['path']);raw=panel(out/'raw.csv')
 frames={k:panel(out/('snapshots_'+k+'.csv'))for k in TAGS};expected={k:{}for k in TAGS}
 byissuer=defaultdict(list)
 for path in source:
  file=Path(path)
  if '/sec_raw/'in path and file.name!='companyfacts.json'and not file.name.endswith('.receipt.json'):byissuer[file.parent.name].append(file)
 states=fields=known=source_rows=proofs_count=finite=0;maximum_error=0.
 for path in sorted((out/'issuers').glob('*.json')):
  issuer=read(path);cik=issuer['issuer_cik'];symbol=issuer['symbol'];metadata={}
  for file in byissuer[cik]:
   doc=read(file);rows=doc['filings']['recent']if 'filings'in doc else doc
   assert len({len(v)for v in rows.values()})==1
   for i,form in enumerate(rows['form']):
    if form not in FORMS:continue
    available=pd.Timestamp(rows['acceptanceDateTime'][i]);assert available.tzinfo is not None
    available+=pd.Timedelta(hours=1)
    value=dict(accession=rows['accessionNumber'][i],form=form,period_end=rows['reportDate'][i],filed=rows['filingDate'][i],available_at=available)
    acc=value['accession']
    if acc in metadata:assert metadata[acc]==value
    metadata[acc]=value
  facts=read(next(x for x in source if x.endswith('/'+cik+'/companyfacts.json')));assert int(facts['cik'])==int(cik)
  indexed=defaultdict(list)
  for field,tag in TAGS.items():
   for unit,rows in facts.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).items():
    for row in rows:indexed[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,unit=unit,tag=tag))
  for state in issuer['states']:
   day=pd.Timestamp(state['decision']);now=pd.Timestamp(state['asof']);snapshot=issuer['proofs'][state['proof_sha256']]
   assert hashlib.sha256(json.dumps(snapshot,sort_keys=True,allow_nan=False).encode()).hexdigest()==state['proof_sha256']
   choices=[v for v in metadata.values()if v['available_at']<=now and v['period_end']<=str(now.date())and v['filed']<=str(now.date())]
   amounts={k:None for k in TAGS}
   if choices:
    selected=max(choices,key=lambda v:(v['period_end'],v['available_at'],v['accession']))
    for key in ['accession','period_end','form','filed']:assert snapshot[key]==selected[key]
    assert pd.Timestamp(snapshot['available_at'])==selected['available_at']
    if now-selected['available_at']<=pd.Timedelta(days=550)and selected['form']in{'10-K','10-K/A'}:
     for field in TAGS:
      rows=indexed[field,selected['accession'],selected['period_end'],selected['form']]
      usd=[v for v in rows if v.get('filed')and v['filed']<=str(now.date())and v.get('start')is None and v['unit']=='USD']
      values=[number(v.get('val'))for v in usd]
      if usd and all(v is not None and row['filed']==selected['filed']for v,row in zip(values,usd,strict=True))and len(set(values))==1:
       value=values[0]
       try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
       except(ValueError,OverflowError):valid=False
       if valid:amounts[field]=value;source_rows+=len(usd)
   for field,value in amounts.items():
    if value is None:assert snapshot[field]is None and pd.isna(frames[field].at[day,symbol])
    else:
     assert Decimal(snapshot[field])==value and frames[field].at[day,symbol]==float(value);known+=1
    expected[field][(day.to_period('M'),symbol)]=value;fields+=1
   states+=1
  proofs_count+=len(issuer['proofs'])
 # Exactly bind the current/prior calendar snapshots independently of native lag helper.
 lag_cells=0
 for field in TAGS:
  for lag in [0,12]:
   actual=panel(out/('investment_'+field+('_lag12m'if lag else '')+'.csv'))
   assert actual.index.equals(base.index)and actual.columns.equals(base.columns)
   for day in base.index:
    for symbol in base.columns:
     value=expected[field].get((day.to_period('M')-lag,symbol));observed=actual.at[day,symbol]
     assert pd.isna(observed)==(value is None)
     if value is not None:assert observed==float(value)
     lag_cells+=1
 for day in base.index:
  for symbol in base.columns:
   current=day.to_period('M');prior=current-12
   values=[expected[field].get((period,symbol))for field,period in [('gross_ppe',current),('gross_ppe',prior),('inventory',current),('inventory',prior),('assets',prior)]]
   valid=all(v is not None for v in values)and values[-1]>0 and pd.notna(base.at[day,symbol])
   assert pd.notna(raw.at[day,symbol])==valid
   if valid:
    ppe,old_ppe,inv,old_inv,asset=values;value=-((ppe-old_ppe)+(inv-old_inv))/asset
    error=abs(float(value)-raw.at[day,symbol]);assert error<1e-12;maximum_error=max(maximum_error,error);finite+=1
 assert states==26730 and fields==80190 and lag_cells==124740
 save(HERE/'independent_input_verification.json',dict(issuers=495,selected_annual_snapshots_checked=states,distinct_snapshot_proofs=proofs_count,point_field_states_checked=fields,known_point_field_cells=known,original_source_rows_checked=source_rows,exact_calendar_lag_cells=lag_cells,finite_factor_cells_checked=finite,maximum_Decimal_factor_error=maximum_error,new_native_input_or_factor_functions_called=0,current_Assets_required_for_current_factor=False,no_comparative_or_oldreport_or_zero_fallback=True,goal_complete=False))
 print('INDEPENDENT_INVESTMENT',states,fields,lag_cells,finite,maximum_error,flush=True)

if __name__=='__main__':main()
