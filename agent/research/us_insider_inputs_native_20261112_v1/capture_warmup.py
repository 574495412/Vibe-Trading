"""Stage the missing common three-year actor-history warmup;no classification."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
from backtest.loaders.sec_insider import official_quarter_urls,SECInsiderArchiveClient,read_quarter
HERE=Path(__file__).resolve().parent

def main():
 urls=official_quarter_urls((HERE/'runtime/reference/sec_listing.html').read_text());quarters=[f'{y}q{q}' for y in range(2020,2023) for q in range(1,5) if y<2022 or q<=3]
 assert len(quarters)==11;plan=HERE/'warmup_capture_plan.json';assert not plan.exists()
 plan.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),quarters={q:urls[q] for q in quarters},reason='Paper minimum three preceding active years for first2023classification;2022Q4already in primary16quarter collection. Both main and rolling variants need this history;no economic variant chosen or fitted here.',source_notes_sha256=hashlib.sha256((HERE/'classification_source_notes.json').read_bytes()).hexdigest(),no_classification_or_factor_or_returns=True),indent=2)+'\n')
 client=SECInsiderArchiveClient();receipts=[]
 for q in quarters:
  p=HERE/'runtime/warmup_archives'/(q+'_form345.zip')
  try:
   receipt=client.fetch(urls[q],p);data=read_quarter(p);receipts.append(dict(quarter=q,status='CAPTURED',receipt=receipt,table_rows={k:len(v) for k,v in data['tables'].items()}))
  except Exception as exc:
   receipts.append(dict(quarter=q,status='FAILED',error=str(exc)));(HERE/'warmup_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');raise
  (HERE/'warmup_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');print('WARMUP',q,receipts[-1]['table_rows'],flush=True)
 (HERE/'warmup_capture_completion.json').write_text(json.dumps(dict(expected_quarters=11,captured_quarters=11,per_quarter_schema_keys_and_foreign_keys_checked=True,combined27quarter_actor_history_not_yet_reconciled=True,insider_classifications_computed=0,new_factor_values=0,new_native_accounts=0),indent=2)+'\n')
if __name__=='__main__':main()
