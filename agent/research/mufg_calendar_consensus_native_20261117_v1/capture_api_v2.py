"""Use the publisher's actual public read-only browser search API."""
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urljoin,urlsplit
import hashlib,json,re,shutil,time
import pandas as pd
import requests
from bs4 import BeautifulSoup
from freeze_and_capture import HERE,save,read,sha

def main():
 assert read(HERE/'document_capture.json')['complete']
 assert not(HERE/'source_discovery_addendum_v2.json').exists()
 original=read(HERE/'protocol.json')
 script=read(HERE/'public_search_script_receipt.json')
 assert script['status']==200 and sha(script['path'])==script['sha256']
 endpoint='https://www.mufgresearch.com/umbraco/api/PublicationFilter/filter'
 template=dict(isCategoryPage=False,categories=[],publications=[],regions=[],tags=[],
  page=1,searchTerm='FX Weekly',dateFrom='2023-03-01',dateTo='2026-08-31',sortBy='date',archived=False)
 save(HERE/'source_discovery_addendum_v2.json',dict(at=datetime.now(timezone.utc).isoformat(),
  reason='GETpaginationlinksareinterceptedbypublicbrowserJS;all21rawGETrequestsreturnedpage1andselected0documents. ActualJSit()/Y()POSTsthisread-onlyfilterendpoint.',
  source_endpoint=endpoint,body_template=template,max_catalog_pages=22,max_documents=42,retries=0,
  unchanged_source_admission_financial_gate_rule_and_account=True,before_new_calendar_values_states_or_accounts=True,
  script_receipt=script,prior_zero_document_capture_preserved=True))
 save(HERE/'capture_api_v2_freeze.json',dict(script_sha256=sha(__file__),protocol_sha256=sha(HERE/'protocol.json'),
  addendum_sha256=sha(HERE/'source_discovery_addendum_v2.json')))
 out=HERE/'catalog_v2';out.mkdir();docs=HERE/'documents_v2';docs.mkdir()
 receipts=[];total=0
 def fetch(url,path,payload=None):
  nonlocal total
  assert shutil.disk_usage(HERE).free>=300*1024**2
  rec=dict(url=url,request_body=payload,method='POST_readonly_publication_search'if payload else'GET',
   requested_at=datetime.now(timezone.utc).isoformat(),path=str(path))
  try:
   r=requests.post(url,json=payload,timeout=35,stream=True)if payload else requests.get(url,timeout=35,stream=True)
   rec.update(status=r.status_code,final_url=r.url);body=b''
   for part in r.iter_content(65536):
    body+=part
    if len(body)>2*1024**2 or total+len(body)>64*1024**2:raise ValueError('Source byte bound')
   total+=len(body);path.write_bytes(body);rec.update(bytes=len(body),sha256=sha(path),complete=True)
  except Exception as e:rec.update(complete=False,error=repr(e))
  rec['completed_at']=datetime.now(timezone.utc).isoformat();receipts.append(rec)
  save(HERE/'capture_progress_v2.json',dict(receipts=receipts,total_source_bytes=total))
  return rec
 entries={};pages=[];seen=set()
 for page in range(1,23):
  payload={**template,'page':page};rec=fetch(endpoint,out/f'search_{page}.html',payload)
  if rec.get('status')!=200 or not rec.get('complete'):break
  assert rec['sha256']not in seen,'Publisher returned duplicate page bytes'
  seen.add(rec['sha256']);soup=BeautifulSoup(Path(rec['path']).read_bytes(),'html.parser')
  active=[x.get_text(' ',strip=True)for x in soup.select('.pagination__item--active')]
  assert active==[str(page)]or(page==1 and not soup.select('.pagination')),(page,active)
  pages.append(rec)
  for a in soup.select('a[href]'):
   url=urljoin('https://www.mufgresearch.com',a['href']);path=urlsplit(url).path
   match=re.fullmatch(r'/fx/fx-weekly-(\d{1,2})-([a-z]+)-(20\d{2})/',path)
   if match:
    day=datetime.strptime(' '.join(match.groups()),'%d %B %Y').date()
    entries[url]=dict(source_url=url,publication_date=str(day),catalog_page=page)
  print('API_CATALOG',page,len(entries),rec['bytes'],flush=True)
  if not soup.select('[data-navigation="next"]'):break
  time.sleep(.1)
 selected=[];missing=[]
 for item in original['planned_releases']:
  if item['release_at']is None:
   missing.append({**item,'reason':'no_original_initial_release'});continue
  release=pd.Timestamp(item['release_at']).tz_convert('America/New_York').date()
  eligible=[e for e in entries.values()if 1<=(release-datetime.fromisoformat(e['publication_date']).date()).days<=10]
  if not eligible:
   missing.append({**item,'reason':'no_non_template_publisher_report_before_release'});continue
  latest=max(e['publication_date']for e in eligible);chosen=[e for e in eligible if e['publication_date']==latest]
  if len(chosen)!=1:
   missing.append({**item,'reason':'ambiguous_latest_publisher_report'});continue
  selected.append({**item,**chosen[0]})
 save(HERE/'catalog_selection_v2.json',dict(entries=list(entries.values()),selected=selected,missing=missing,catalog_pages=len(pages),
  distinct_reports=len({e['source_url']for e in selected}),selection_before_numeric_values=True))
 assert len({e['source_url']for e in selected})<=42
 captures=[];cache={};probe=read(HERE/'probe_receipts.json')[1]
 for item in selected:
  url=item['source_url']
  if url in cache:rec=cache[url];reused=True
  elif url==probe['url']:
   assert sha(probe['path'])==probe['sha256'];rec=probe;reused=True
  else:rec=fetch(url,docs/(item['reference_period']+'.html'));reused=False
  cache[url]=rec;captures.append({**item,'receipt':rec,'reused':reused})
  save(HERE/'document_capture_v2.json',dict(captures=captures,missing=missing,complete=False))
  print('DOCUMENT',item['reference_period'],rec.get('status'),rec.get('bytes'),flush=True);time.sleep(.1)
 save(HERE/'document_capture_v2.json',dict(captures=captures,missing=missing,complete=True,
  new_source_requests=len(receipts),total_source_bytes=total,source_selection_complete=True,source_admission_pending=True))
 print('CAPTURE_V2_COMPLETE',len(captures),len(missing),len(receipts),flush=True)

if __name__=='__main__':main()
