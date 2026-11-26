from datetime import datetime,timezone
from common import HERE,save,sha
from backtest.loaders._http import throttled_get
url='https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/d104936dex991.htm';p=HERE/'runtime/reference/sec_fraction_terms.html'
assert not (HERE/'fraction_terms_plan.json').exists();save(HERE/'fraction_terms_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),url=url,reason='Same original completed8Kpress release states cash in lieu of fractional Waters shares;no assumed actual proceeds or agent-sale timing'))
r=throttled_get(url,host_key='bdx_primary_sources',min_interval=1.,headers={'User-Agent':'Vibe-Trading/0.1.18 public research'},timeout=25,stream=True)
body=bytearray()
try:
 for chunk in r.iter_content(65536):
  if len(body)+len(chunk)>1000000:raise ValueError('bounded source exceeds1MB')
  body.extend(chunk)
 p.write_bytes(body);save(HERE/'fraction_terms_receipt.json',dict(url=url,path=str(p),status=r.status_code,bytes=len(body),sha256=sha(p),captured_at=datetime.now(timezone.utc).isoformat()))
 print('FRACTION_TERMS',r.status_code,flush=True)
finally:r.close()
