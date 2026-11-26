from datetime import datetime,timezone
from common import HERE,save,sha
from backtest.loaders._http import throttled_get
p=HERE/'runtime/reference/asrol.py.txt';url='https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/utils/asrol.py'
assert not (HERE/'asrol_capture_plan.json').exists();save(HERE/'asrol_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),url=url,scope='Confirm called helper boundary semantics;current cohort model already frozen,not a new tuning permission'))
r=throttled_get(url,host_key='opensourceap_trend_source',min_interval=.5,timeout=25,stream=True);body=bytearray()
try:
 for chunk in r.iter_content(65536):
  if len(body)+len(chunk)>1000000:raise ValueError('Source1MBcap')
  body.extend(chunk)
 p.write_bytes(body);save(HERE/'asrol_source_receipt.json',dict(url=url,path=str(p),status=r.status_code,sha256=sha(p),bytes=len(body),captured_at=datetime.now(timezone.utc).isoformat()));print('ASROL_SOURCE',r.status_code,flush=True)
finally:r.close()
