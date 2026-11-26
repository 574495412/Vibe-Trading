"""Bounded primary evidence for one actually-held stock distribution."""
from datetime import datetime,timezone
from common import HERE,ROOT,read,save,sha
from backtest.loaders._http import throttled_get
URLS={
 'sec_index.html':'https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/0001193125-26-042827-index.html',
 'sec_completion.html':'https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/d104936d8k.htm',
 'sec_submissions.json':'https://data.sec.gov/submissions/CIK0000010795.json',
 'issuer_completion.html':'https://investors.bd.com/sec-filings/all-sec-filings/content/0001193125-26-042827/d104936d8k.htm',
 'issuer_due_bills.pdf':'https://d1io3yog0oux5.cloudfront.net/_f93a7190cb6900995fce2a9b01ac0b4e/bd/news/2026-01-27_BD_Announces_Record_Date_for_the_Spin_Off_of_its_932.pdf',
}
def main():
 assert not (HERE/'capture_plan.json').exists()
 save(HERE/'capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),scope='Single held BDXparent-retaining distribution:exact ratio,completed status,due bills,ex-date and fractional-right terms;not market data or cash dividend collection',urls=URLS,one_attempt_per_source_no_identity_rotation=True,max_bytes_each=4000000,before_new_economic_results=True))
 receipts=[]
 for name,url in URLS.items():
  path=HERE/'runtime/reference'/name;r=None;body=bytearray();row=dict(url=url,path=str(path),capture_started_at=datetime.now(timezone.utc).isoformat())
  try:
   r=throttled_get(url,host_key='bdx_primary_sources',min_interval=1.,headers={'User-Agent':'Vibe-Trading/0.1.18 public research'},timeout=25,stream=True)
   row.update(status=r.status_code,final_url=r.url)
   for chunk in r.iter_content(65536):
    if len(body)+len(chunk)>4000000:raise ValueError('Source exceeds4MBbounded contract')
    body.extend(chunk)
   path.write_bytes(body);row.update(bytes=len(body),sha256=sha(path))
  except Exception as exc:
   row['error']=str(exc)
   if body:path.write_bytes(body);row.update(bytes=len(body),sha256=sha(path))
  finally:
   if r is not None:r.close()
  row['capture_finished_at']=datetime.now(timezone.utc).isoformat();receipts.append(row);save(HERE/'source_receipts.json',receipts);print(name,row.get('status'),row.get('error',''),flush=True)
if __name__=='__main__':main()
