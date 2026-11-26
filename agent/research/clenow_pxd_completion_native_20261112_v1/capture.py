"""Bounded primary-source capture for the single held PXD merger;no market feed."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,requests
HERE=Path(__file__).resolve().parent
URLS={
 'sec_index.html':'https://www.sec.gov/Archives/edgar/data/34088/000095010324006322/0000950103-24-006322-index.html',
 'sec_completion.html':'https://www.sec.gov/Archives/edgar/data/34088/000095010324006322/dp210867_8k.htm',
 'nasdaq_wire.html':'https://www.nasdaq.com/press-release/exxonmobil-completes-acquisition-of-pioneer-natural-resources-2024-05-03',
 'issuer_release.html':'https://corporate.exxonmobil.com/news/news-releases/2024/0503_exxonmobil-completes-acquisition-of-pioneer-natural-resources',
 'sec_submissions.json':'https://data.sec.gov/submissions/CIK0000034088.json',
 'issuer_sec_completion.html':'https://investor.exxonmobil.com/sec-filings/all-sec-filings/content/0000950103-24-006322/dp210867_8k.htm',
 'issuer_sec_index.html':'https://investor.exxonmobil.com/sec-filings/all-sec-filings/content/0000950103-24-006322',
}
def main():
 plan=HERE/'capture_plan.json';assert not plan.exists()
 plan.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),scope='Single held PXD merger completion,exact ratio,agent fractional cash policy and publication/SEC clock',urls=URLS,one_request_each_no_identity_rotation=True,no_financial_parameter_change=True,no_new_dividends=True,no_new_returns=True),indent=2)+'\n')
 receipts=[]
 for name,url in URLS.items():
  path=HERE/'runtime/reference'/name;row=dict(url=url,path=str(path),captured_at=datetime.now(timezone.utc).isoformat())
  try:
   r=requests.get(url,headers={'User-Agent':'Vibe-Trading local public research contact research@example.com'},timeout=25)
   path.write_bytes(r.content);row.update(status=r.status_code,final_url=r.url,sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content))
  except requests.RequestException as exc:row['error']=str(exc)
  receipts.append(row);(HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');print(name,row.get('status'),flush=True)
if __name__=='__main__':main()
