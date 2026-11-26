from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,requests
from bs4 import BeautifulSoup
HERE=Path(__file__).resolve().parent
plan=dict(frozen_at=datetime.now(timezone.utc).isoformat(),scope='Read-only two-page original MUFG format/discovery probe,not economic outcomes.',urls=['https://www.mufgresearch.com/search/?archived=true','https://www.mufgresearch.com/fx/fx-weekly-10-may-2024/'],maximum_document_bytes=2097152,retries=0,original_byte_vintage_not_certified=True,old_FactSet_protocol_unchanged=True,orders=0)
(HERE/'source_probe_plan.json').write_text(json.dumps(plan,indent=2)+'\n')
receipts=[]
for i,url in enumerate(plan['urls']):
 r=requests.get(url,timeout=35,stream=True);body=b''
 for chunk in r.iter_content(65536):
  body+=chunk
  if len(body)>plan['maximum_document_bytes']:raise ValueError('Document bound')
 p=HERE/f'probe_{i}.html';p.write_bytes(body)
 receipt=dict(url=url,status=r.status_code,final_url=r.url,path=str(p.resolve()),sha256=hashlib.sha256(body).hexdigest(),bytes=len(body),captured_at=datetime.now(timezone.utc).isoformat());receipts.append(receipt)
 soup=BeautifulSoup(body,'html.parser')
 print('PROBE',i,r.status_code,r.url,len(body),flush=True)
 if i==0:
  print('FORMS',[(f.get('action'),[(e.get('name'),e.get('value'))for e in f.select('input,select')])for f in soup.select('form')])
  print('WEEKLY_LINKS',[(a.get_text(' ',strip=True)[:85],a.get('href'))for a in soup.select('a[href]')if 'weekly' in a.get('href','').lower()][:15])
  print('SCRIPTS',[s.get('src')for s in soup.select('script[src]')])
 else:
  print('META',[(x.get('property')or x.get('name'),x.get('content'))for x in soup.select('meta')if any(t in str(x).lower()for t in ['date','time','published','modified'])])
  print('CANONICAL',[(x.get('rel'),x.get('href'))for x in soup.select('link[rel=canonical]')])
  print('TABLES',len(soup.select('table')))
  for t in soup.select('table'):
   if 'Consensus'in t.get_text():print(t.get_text(' ',strip=True)[:450])
(HERE/'probe_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
