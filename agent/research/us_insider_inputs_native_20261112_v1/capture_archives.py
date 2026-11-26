"""Capture exactly the original quarterly archives required by the matched window."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
from backtest.loaders.sec_insider import official_quarter_urls,SECInsiderArchiveClient,read_quarter
HERE=Path(__file__).resolve().parent

def main():
 listing=HERE/'runtime/reference/sec_listing.html';urls=official_quarter_urls(listing.read_text());quarters=['2022q4']+[f'{y}q{q}' for y in range(2023,2027) for q in range(1,5) if y<2026 or q<=3]
 plan=HERE/'archive_capture_plan.json';assert not plan.exists()
 plan.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),quarters={q:urls[q] for q in quarters},SEC_listing_sha256=hashlib.sha256(listing.read_bytes()).hexdigest(),reason='Matched2023Mar31-Aug2026decisions with one-calendar-month-lag and3month source filing windows;adjacent quarters retain late boundary filings',no_new_market_or_dividend_requests=True,no_factor_values_or_returns=True),indent=2)+'\n')
 client=SECInsiderArchiveClient();receipts=[]
 for q in quarters:
  p=HERE/'runtime/archives'/(q+'_form345.zip')
  try:
   receipt=client.fetch(urls[q],p);data=read_quarter(p)
   receipts.append(dict(quarter=q,status='CAPTURED',receipt=receipt,table_rows={n:len(t) for n,t in data['tables'].items()},source_columns=data['source_columns']))
  except Exception as exc:
   receipts.append(dict(quarter=q,status='FAILED',error=str(exc)));(HERE/'archive_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');raise
  (HERE/'archive_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');print('ARCHIVE',q,receipts[-1]['table_rows'],flush=True)
 (HERE/'archive_capture_completion.json').write_text(json.dumps(dict(expected_quarters=len(quarters),captured_quarters=len(receipts),new_factor_values=0,new_native_accounts=0,historical_vintage_certified=False),indent=2)+'\n')
if __name__=='__main__':main()
