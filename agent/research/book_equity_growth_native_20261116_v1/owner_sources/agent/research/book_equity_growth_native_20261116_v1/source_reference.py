"""Independent raw-point consumer reused from the audited input study."""
from datetime import date
from decimal import Decimal,InvalidOperation
from math import isfinite
FIELDS=['CommonStockholdersEquity', 'StockholdersEquity', 'PreferredStockSharesIssued', 'PreferredStockValue', 'PreferredStockSharesOutstanding', 'PreferredStockLiquidationPreferenceValue']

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
