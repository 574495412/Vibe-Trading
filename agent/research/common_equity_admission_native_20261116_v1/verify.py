"""Independent raw metadata/point identity/proceeds re-selection;no alpha/NAV."""
from collections import defaultdict,Counter
from pathlib import Path
from datetime import date
from decimal import Decimal,InvalidOperation
from math import isfinite
import hashlib,json
import pandas as pd
import numpy as np
from common import HERE,read,save,sha,panel

FIELDS=['CommonStockholdersEquity','StockholdersEquity','PreferredStockSharesIssued','PreferredStockValue','PreferredStockSharesOutstanding','PreferredStockLiquidationPreferenceValue']
DEBT='ProceedsFromIssuanceOfLongTermDebt'

def number(value):
 if isinstance(value,bool):return None
 try:n=Decimal(str(value))
 except(InvalidOperation,ValueError):return None
 return n if n.is_finite()else None

def point(rows,tag,selected,asof):
 visible=[]
 for r in rows:
  try:
   if r.get('filed')and date.fromisoformat(r['filed'])<=asof.date():visible.append(r)
  except(ValueError,TypeError):continue
 instant=[r for r in visible if r.get('start')is None];unit='shares'if tag in ['PreferredStockSharesIssued','PreferredStockSharesOutstanding']else'USD'
 exact=[r for r in instant if r['unit']==unit];nums=[number(r.get('val'))for r in exact]
 state='missing'if not visible else'not_point'if not instant else'wrong_unit'if not exact else'known'
 if exact and any(v is None or r['filed']!=selected['filingDate']for r,v in zip(exact,nums)):state='invalid_value_or_filing_date'
 elif len(set(nums))>1:state='conflict'
 value=nums[0]if state=='known'else None
 if value is not None:
  if tag not in FIELDS[:2]and(value<0 or unit=='shares'and value!=int(value)):state,value='invalid_preferred_amount_or_share_count',None
  else:
   try:valid=isfinite(float(value))and not(float(value)==0 and value!=0)
   except(ValueError,OverflowError):valid=False
   if not valid:state,value='unrepresentable',None
 return state,value,exact

def main():
 assert not(HERE/'independent_verification.json').exists()
 p=read(HERE/'admission_protocol.json');freeze=read(HERE/'implementation_freeze.json')
 for path,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==h,path
 out=HERE/'runtime';equity=panel(out/'common_equity.csv');debt=panel(out/'gross_longterm_proceeds.csv');base=panel(p['inputs']['baseline']);cap=panel(p['inputs']['market_proxy']);labels=panel(p['inputs']['labels'])
 counts=Counter();methods=Counter();negative=0;selected_ids=0;source_rows=0;future_rows=0;future_issuers=0
 for path in sorted((out/'issuers').glob('*.json')):
  proof=read(path);source=read(Path(p['inputs']['financial_source_root'])/path.name);facts_path=next(s for s in source['sources']if s.endswith('/companyfacts.json'));meta={}
  for original in source['sources']:
   if original==facts_path:continue
   obj=read(original);cols=obj['filings']['recent']if'filings'in obj else obj
   for i,form in enumerate(cols['form']):
    if form not in {'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}or cols['filingDate'][i]<'2019-01-01':continue
    r={key:cols[key][i]for key in ['accessionNumber','reportDate','filingDate','acceptanceDateTime']};r['form']=form;r['available']=pd.Timestamp(r['acceptanceDateTime'])+pd.Timedelta(hours=1)
    assert r['available'].tzinfo is not None
    if r['accessionNumber']in meta:assert meta[r['accessionNumber']]==r
    meta[r['accessionNumber']]=r
  gaap=read(facts_path).get('facts',{}).get('us-gaap',{});indexed=defaultdict(list)
  for tag in FIELDS+[DEBT]:
   for unit,rows in gaap.get(tag,{}).get('units',{}).items():
    for r in rows:indexed[r.get('accn'),r.get('end'),r.get('form'),tag].append(dict(r,unit=unit,tag=tag))
  later=sum(isinstance(r.get('filed'),str)and r['filed']>'2024-12-31'for rows in indexed.values()for r in rows)
  assert later==proof['actual_future_rows'];future_rows+=later;future_issuers+=later>0
  for state in proof['states']:
   counts['stock_month_states']+=1;day=state['decision'];now=pd.Timestamp(state['asof']);symbol=state['symbol'];stamp=pd.Timestamp(day)
   obj=proof['proofs'][state['proof_sha256']];assert hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()==state['proof_sha256']
   a=obj['common'];d=obj['debt'];known=[r for r in meta.values()if r['available']<=now and r['reportDate']<=day and r['filingDate']<=day]
   expected=None;method=None;debt_value=None
   if known:
    selected=max(known,key=lambda r:(r['reportDate'],r['available'],r['accessionNumber']));selected_ids+=1
    for k,j in [('accession','accessionNumber'),('period_end','reportDate'),('filed','filingDate'),('form','form')]:assert a[k]==selected[j]
    assert pd.Timestamp(a['available_at'])==selected['available']
    supported=selected['form']in {'10-K','10-K/A'}and now-selected['available']<=pd.Timedelta(days=550)
    if supported:
     fields={}
     for tag in FIELDS:
      fields[tag]=point(indexed[selected['accessionNumber'],selected['reportDate'],selected['form'],tag],tag,selected,now)
      status,value,rows=fields[tag];native=a['fields'][tag];assert native['status']==status and native['source_rows']==rows
      assert (native['value']is None)if value is None else Decimal(native['value'])==value
      source_rows+=len(rows)
     direct,parent,issued,par,outstanding,liquidation=[fields[tag]for tag in FIELDS]
     derived=parent[1]if all(r[0]=='known'for r in [parent,issued,par])and issued[1]==0 and par[1]==0 and all(r[0]=='missing'or r[0]=='known'and r[1]==0 for r in [outstanding,liquidation])else None
     if direct[0]=='known':
      if derived is None or direct[1]==derived:expected=direct[1];method='literal_common_equity'
     elif direct[0]=='missing'and derived is not None:expected=derived;method='explicit_no_issued_preferred_identity'
     rows=[]
     for r in indexed[selected['accessionNumber'],selected['reportDate'],selected['form'],DEBT]:
      if not r.get('filed')or r['filed']>day or not r.get('start'):continue
      duration=(date.fromisoformat(r['end'])-date.fromisoformat(r['start'])).days+1
      if 330<=duration<=400:rows.append(r)
     usd=[r for r in rows if r['unit']=='USD'];nums=[number(r.get('val'))for r in usd]
     if usd and len({r['start']for r in usd})==1 and all(v is not None and r['filed']==selected['filingDate']for r,v in zip(usd,nums))and len(set(nums))==1:
      n=nums[0]
      if n>=0 and isfinite(float(n))and not(float(n)==0 and n!=0):debt_value=n
     assert d['source_rows']==usd;source_rows+=len(usd)
   assert (expected is not None)==(a['status']=='KNOWN_COMMON_EQUITY')
   if expected is None:assert a['value']is None and pd.isna(equity.at[stamp,symbol])
   else:
    assert number(a['value'])==expected and float(expected)==equity.at[stamp,symbol]and a['method']==method
    methods[method]+=1;counts['known_equity']+=1;negative+=expected<0
   assert (debt_value is not None)==(d['status']=='KNOWN_GROSS_LONGTERM_DEBT_ISSUANCE')
   if debt_value is None:assert d['value']is None and pd.isna(debt.at[stamp,symbol])
   else:assert number(d['value'])==debt_value and float(debt_value)==debt.at[stamp,symbol];counts['known_debt']+=1
 assert counts['stock_month_states']==20790
 observed=read(HERE/'input_verification.json');assert counts['known_equity']==observed['common_known_cells']and counts['known_debt']==observed['gross_proceeds_known_cells']and negative==observed['common_negative_cells']
 both=equity.ge(0)&debt.ge(0)&cap.gt(0)&base.notna()&labels.notna()
 assert {str(d.date()):int(both.loc[d].sum())for d in both.index}==observed['joint_label_coverage']
 assert not observed['input_gate_for_frozen_debt_candidate']
 for path,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==h,path
 save(HERE/'independent_verification.json',dict(stock_month_states=counts['stock_month_states'],selected_filing_identity_checks=selected_ids,
  known_common_equity=counts['known_equity'],known_negative_common_equity=negative,known_gross_debt_proceeds=counts['known_debt'],raw_source_rows_checked=source_rows,methods=dict(methods),
  actual_future_fact_rows=future_rows,issuers_with_actual_future_rows=future_issuers,full_input_panels_exact=True,original_debt_candidate_input_gate=False,
  new_Registry_scores=0,new_FA=0,new_accounts=0,no_independent_funded_engine=True,goal_complete=False))
 print('VERIFIED_COMMON_EQUITY_INPUTS',dict(counts),source_rows,future_rows,flush=True)
if __name__=='__main__':main()
