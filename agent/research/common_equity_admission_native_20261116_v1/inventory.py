"""Read cached official tag definitions/presence before selecting value rules."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2]
TAGS=['CommonStockholdersEquity','StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','PreferredStockCarryingValue','PreferredStockValue','PreferredStockSharesIssued','PreferredStockSharesOutstanding','RedeemablePreferredStockCarryingAmount','PreferredStockRedemptionValue','PreferredStockLiquidationPreferenceValue']
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main():
 assert not(H/'inventory_protocol.json').exists()
 save(H/'inventory_protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),scope='Cached official SEC tag definitions/presence only;no new stock features,field amounts,FA or return outcomes',tags=TAGS,missing_preferred_never_zero=True,no_new_data_requests=True))
 source=R/'agent/research/broad_universe_source_audit_20261105_v1/financial_coverage';counts={k:0 for k in TAGS};definitions={k:{}for k in TAGS};hashes={};records=0
 for p in sorted(source.glob('*.json')):
  s=read(p);facts_path=next(q for q in s['sources']if q.endswith('/companyfacts.json'));facts=read(facts_path).get('facts',{}).get('us-gaap',{});hashes[facts_path]=sha(facts_path);records+=1
  for tag in TAGS:
   if tag in facts:
    counts[tag]+=1;r=facts[tag];desc=(r.get('label',''),r.get('description',''));key=hashlib.sha256(repr(desc).encode()).hexdigest()
    definitions[tag].setdefault(key,dict(label=desc[0],description=desc[1],example_source=facts_path))
 save(H/'inventory.json',dict(issuer_records=records,counts=counts,definitions=definitions))
 save(H/'inventory_dependencies.json',hashes)
 print(json.dumps(dict(issuer_records=records,counts=counts,definitions=definitions),indent=2))
if __name__=='__main__':main()
