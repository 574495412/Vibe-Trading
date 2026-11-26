"""Probe two original SEC archives before any full-data or factor calculation."""
from pathlib import Path
from datetime import datetime,timezone
import json
from backtest.loaders.sec_insider import official_quarter_urls,SECInsiderArchiveClient,read_quarter
HERE=Path(__file__).resolve().parent

def main():
 receipts=json.loads((HERE/'source_receipts.json').read_text());listing=next(r for r in receipts if r['path'].endswith('sec_listing.html'));assert listing['status']==200
 urls=official_quarter_urls(Path(listing['path']).read_text());plan=HERE/'probe_plan.json';assert not plan.exists()
 plan.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),quarters={q:urls[q] for q in ['2023q1','2026q3']},original_SEC_only=True,no_identity_rotation_or_mirror_substitution=True,no_factor_values_or_returns=True),indent=2)+'\n')
 client=SECInsiderArchiveClient();result=[]
 for q in ['2023q1','2026q3']:
  path=HERE/'runtime/archives'/(q+'_form345.zip');receipt=client.fetch(urls[q],path);data=read_quarter(path)
  result.append(dict(quarter=q,receipt=receipt,table_rows={n:len(f) for n,f in data['tables'].items()},source_columns=data['source_columns']))
  (HERE/'probe_receipts.json').write_text(json.dumps(result,indent=2)+'\n');print('PROBE',q,result[-1]['table_rows'],flush=True)
if __name__=='__main__':main()
