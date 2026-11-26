"""Independent supporting reported-share consumer;no native loader imports."""
from datetime import date
from decimal import Decimal
import numpy as np
import pandas as pd

def expected_cap(row,symbol,now,quote):
    if (not row or row.get('lifecycle_exclusion') or row.get('market_proxy_unknown_reason')
            or row.get('symbols')!=[symbol] or pd.Timestamp(row['asof'])>now
            or pd.Timestamp(row['asof']).date()!=now.date()):return None
    s=row['reported_shares'];r=row['rolled_shares']
    if s.get('status')!='AVAILABLE_REPORTED_SHARES' or r.get('status')!='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES':return None
    if pd.Timestamp(s['available_at'])>pd.Timestamp(row['asof']) or not 0<=(now.date()-date.fromisoformat(s['observation_date'])).days<=183:return None
    if s.get('unit')!='shares' or s.get('tag')!='dei:EntityCommonStockSharesOutstanding':return None
    n=Decimal(s['value']);quantity=n;old=s['observation_date']
    if n<=0 or n!=int(n) or not s['report_date']<=old<=s['filed_date']:return None
    for event in r['events']:
        ratio=Decimal(event['ratio'])
        if event['symbol']!=symbol or event['kind']!='INTEGER_FORWARD_SPLIT_MODEL' or not old<event['session']<=str(now.date()) or ratio<2 or ratio!=int(ratio):return None
        quantity*=ratio;old=event['session']
    if quantity!=Decimal(r['value']) or not np.isfinite(quote) or Decimal(str(quote))!=Decimal(row['nominal_quote']):return None
    cap=quantity*Decimal(row['nominal_quote']);assert cap==Decimal(row['market_value_proxy'])
    for item in s['source_rows']:
        if (item.get('accn')!=s['accession'] or item.get('form')!=s['form'] or item.get('start') is not None
                or item.get('end')!=s['observation_date'] or Decimal(str(item['val']))!=n
                or item['filed']!=s['filed_date'] or item['filed']>str(now.date())):return None
    return cap if cap>0 and s['source_rows'] else None

