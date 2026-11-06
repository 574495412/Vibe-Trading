"""Expand the source backlog without mixing unavailable contracts into returns."""
from datetime import datetime,timezone
import requests
from common import HERE,save,sha
rows=[]
for name,url,reason in [
 ('aqr_tsmom','https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum','Multiasset longshort futures trend. Native cash-equity contract lacks roll calendars, margin and tradable futures history; publisher aggregatefactorreturns cannot become cash account profits.'),
 ('cboe_buywrite','https://cdn.cboe.com/api/global/us_indices/governance/BXM_Methodology.pdf','Exchange defined stockpluscall option premium strategy; requires historicaloptionstrikes/quotes/exercise/settlement andnativeoptionsaccount. Equity-return correlation must be measured, notassumed low.'),
 ('nber_pairs','https://www.nber.org/papers/w7032','Relativevaluepairs meanreversion, not long-onlyloserranking. NeedsPITpairsformation,shortborrowavailability/fees/recalls andnativeborrowaccount.'),
 ('qc_pairs','https://www.quantconnect.com/docs/v2/research-environment/applying-research/pca-and-pairs-trading','Officialsource implementationentry; avoid fittingPCA/cointegration onfullhistory andbackfilling. Requirescausalformation andshortborrowinputs.')]:
 suffix='.pdf'if '.pdf'in url else'.html';path=HERE/'sources'/('queue_'+name+suffix)
 try:
  res=requests.get(url,timeout=40);res.raise_for_status();path.write_bytes(res.content)
  row={'id':name,'url':url,'path':str(path),'sha256':sha(path),'status':'SOURCE_CAPTURED_NOT_REPRODUCED','reason':reason}
 except Exception as exc:row={'id':name,'url':url,'status':'CAPTURE_UNAVAILABLE','reason':reason,'error':str(exc)}
 rows.append(row)
save(HERE/'source_queue.json',{'captured_at':datetime.now(timezone.utc).isoformat(),'rules_added_to_active_batches':False,'sources':rows})
print([(x['id'],x['status'])for x in rows])
