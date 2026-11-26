import sys,json
from pathlib import Path
from acquire_longbridge import LongbridgeLoader,HERE
from common import save,sha
l=LongbridgeLoader();rows=[]
for s,day in [('DISH.US','2023-08-01'),('ATVI.US','2023-08-01'),('WBA.US','2025-08-25')]:
 try:
  f=l.fetch([s],day,day,interval='1m').get(s)
  rows.append({'symbol':s,'day':day,'rows':len(f) if f is not None else 0,'status':'observed' if f is not None and len(f)>0 else 'missing'})
 except Exception as e:rows.append({'symbol':s,'day':day,'status':'missing','error_type':type(e).__name__})
 print('LONG_MINUTE_COVERAGE',rows[-1],flush=True)
save(HERE/'long_minute_coverage.json',{'target':'Original fixed cohort 2023-04..2026-09; targeted retired-name prerequisite check, not complete coverage census','checks':rows,'all_target_inputs_admitted':False,'missing_is_not_zero_or_no_opportunity':True,'alias_inference_used':False,'account_returns_computed':False})
