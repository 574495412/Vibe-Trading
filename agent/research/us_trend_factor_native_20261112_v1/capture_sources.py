from datetime import datetime,timezone
from common import HERE,save,sha
from backtest.loaders._http import throttled_get
PIN='9f053398c4995651d822e90d81526d0644c6f3e5';BASE=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{PIN}/'
urls={'TrendFactor.py.txt':BASE+'Signals/pyCode/Predictors/TrendFactor.py','EarningsStreak.py.txt':BASE+'Signals/pyCode/Predictors/EarningsStreak.py','SignalDoc.csv.txt':BASE+'SignalDoc.csv','LICENSE.txt':BASE+'LICENSE','README.md.txt':BASE+'README.md'}
assert not (HERE/'source_capture_plan.json').exists();save(HERE/'source_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),scope='Source method and input audit before choosing implementation;no new factor or account values',commit=PIN,urls=urls,no_source_code_execution_or_import=True))
rows=[]
for name,url in urls.items():
 p=HERE/'runtime/reference'/name;r=None;data=bytearray();rec=dict(url=url,path=str(p),started_at=datetime.now(timezone.utc).isoformat())
 try:
  r=throttled_get(url,host_key='opensourceap_trend_source',min_interval=.5,timeout=25,stream=True)
  for chunk in r.iter_content(65536):
   if len(data)+len(chunk)>1000000:raise ValueError('Source exceeds1MB')
   data.extend(chunk)
  p.write_bytes(data);rec.update(status=r.status_code,sha256=sha(p),bytes=len(data))
 except Exception as exc:rec['error']=str(exc)
 finally:
  if r is not None:r.close()
 rows.append(rec);save(HERE/'source_receipts.json',rows);print(name,rec.get('status'),flush=True)
