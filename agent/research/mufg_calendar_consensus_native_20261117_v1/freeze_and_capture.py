"""Bounded original-publisher calendar discovery/capture, without outcomes."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import urljoin,urlsplit,parse_qs
import hashlib,json,re,shutil,time
import pandas as pd
import requests
from bs4 import BeautifulSoup

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
 assert not(HERE/'protocol.json').exists()
 baseline=HERE.parent/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
 releases=HERE.parent/'macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv'
 months=pd.to_datetime(pd.read_csv(baseline,index_col=0).index).to_period('M')-1
 actuals=pd.read_csv(releases);initial=actuals[actuals.series_id.eq('CPI_YOY')&actuals.release_stage.eq('initial')]
 planned=[]
 for month in months:
  rows=initial[initial.reference_period.eq(str(month))]
  assert len(rows)<=1
  planned.append(dict(reference_period=str(month),release_at=None if rows.empty else rows.published_at.iloc[0]))
 parent_prepared=HERE.parent/'hrp_allocation_native_20261113_v1/runtime/inputs_recent/prepared.json'
 protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_calendars_values_states_or_accounts=True,
  source='Original MUFG FX Weekly calendar;its composite source caption retained literally,not certified Bloomberg-only feed or median.',
  forecast_source_id='MUFG_weekly_calendar',forecast_statistic='consensus_unspecified',primary_series='CPI_YOY',
  source_contract=dict(origin='https://www.mufgresearch.com',publication='FX Weekly',exclude_template_sample_paths=True,
   require_source_url_slug_byline_date_agreement=True,require_explicit_consensus_column=True,
   allow_missing_canonical=True,absent_canonical_not_claimed_present=True,
   measurement='Exact USD CPI YoY row is a declared mapping to US headline CPI percent/YoY/NSA;not core/HICP/SA MoM. Mapping assumption is explicit,not metadata literally stated in every calendar.',
   statistical_definition='Unspecified consensus retained. Never infer mean/median,contributor count,collection time or provider-specific survey from table.',
   clock='Publication date uses Europe/London next midnight upperbound plus1h. Visible and slug date agree;any explicit later revision bounds availability. No retrieval clock used as historical availability.',
   calendar='Exactly one 8-column weekly consensus table. Resolve entire-table numeric date orientation using publication-through12days;reject ambiguous inconsistent dates. GMT/BST must match London offset and original BLS release instant.',
   missing='Missing/duplicate/invalid row,percent,reference,source identity or source date remains unknown. No FactSet/provider mixing or postrelease numeric extraction.',
   vintage='Current original-publisher bytes are research evidence,not certified original historical bytes,revision history or first delivery.'),
  planned_releases=planned,source_selection='Latest non-template FXWeekly report1through10calendar days strictly before original release date;choose by catalog date before examining table values. No earlier-report rescue when latest lacks a forecast.',
  input_gate=dict(known_decisions_gte=32,hot_gte=6,cool_gte=6),
  hypothesis='Positive initial headline CPI YoY minus prior weekly unspecified consensus is hypothesized adverse discount-rate information. Related to earlier inflation-state family,not a newly accepted independent alpha.',
  rule='Latest initial CPI_YOY surprise>0 at exact old month-end close =>budget0.5;known<=0=>1.0;unknown=>originaladaptive. Expected reference decisionmonth-minus1;no older-known fallback.',
  control='Same availability mask known=>1.0,unknown=>originaladaptive;candidate/control Xstandard/stress=4conditional native accounts;oldbaseline financial14hash control.',
  account=dict(USD=10000,start='2023-04-03',end='2026-09-30',universe='originalfixed2022US495+8execution successors',
   leverage=False,whole_shares=True,cash_dividends='all excluded',fee_notional=.003,min_fee_USD=1,slippage=.001,stress='all costs times2',
   stock_scores='unchanged originalbaseline',rebalance='originalmonthlyTop10/drop1',settlement='originalnativecash'),
  target=dict(calendar_cagr_gte=.5,max_drawdown_abs_lte=.25),support_fail='0fundedaccounts/benches and nullCAGR/DD;no gate,provider,series,sign or budget rescue.',
  inputs={str(baseline):sha(baseline),str(releases):sha(releases),str(parent_prepared):sha(parent_prepared)},
  parent_prepared=str(parent_prepared),new_registry_definitions=0,native_factor_analysis_calls=0,
  common_macro_not_repeated_stock_factor=True,independent_OOS=False,goal_complete=False,orders=0,services_changed=False,
  storage=dict(minimum_free_bytes=300*1024**2,per_document_max_bytes=2*1024**2,total_new_source_bytes_max=64*1024**2),
  capture=dict(max_catalog_pages=22,max_selected_documents=42,retries=0,archive_probe_reused=True,discovery_is_not_historical_availability=True))
 save(HERE/'protocol.json',protocol)
 source=ROOT/'agent/backtest/loaders/macro_surprises.py'
 old=HERE/'prior_owner_sources';old.mkdir()
 for p in [source,ROOT/'agent/tests/test_macro_surprises.py']:
  target=old/p.name;target.write_bytes(p.read_bytes())
 save(HERE/'prior_owner_custody.json',dict(files={str(old/p.name):sha(p)for p in [source,ROOT/'agent/tests/test_macro_surprises.py']},
  live_original_macro_owner_sha256=sha(source),old_FactSet_experiment_unchanged=True))
 save(HERE/'capture_freeze.json',dict(protocol_sha256=sha(HERE/'protocol.json'),script_sha256=sha(__file__)))
 receipts=[];total=0
 def fetch(url,path):
  nonlocal total
  assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
  rec=dict(url=url,requested_at=datetime.now(timezone.utc).isoformat(),path=str(path))
  try:
   r=requests.get(url,timeout=35,stream=True);body=b''
   rec.update(status=r.status_code,final_url=r.url)
   for part in r.iter_content(65536):
    body+=part
    if len(body)>2*1024**2 or total+len(body)>64*1024**2:raise ValueError('Source storage bound')
   total+=len(body);path.write_bytes(body)
   rec.update(bytes=len(body),sha256=sha(path),complete=True)
  except Exception as e:rec.update(complete=False,error=repr(e))
  rec['completed_at']=datetime.now(timezone.utc).isoformat();receipts.append(rec)
  save(HERE/'capture_progress.json',dict(receipts=receipts,total_source_bytes=total))
  return rec
 catalog=HERE/'catalog';catalog.mkdir();docs=HERE/'documents';docs.mkdir()
 pages=[(read(HERE/'catalog_probe_receipt.json'),HERE/'catalog_probe.html')]
 for page in range(2,23):
  url='https://www.mufgresearch.com/search/?q=FX%20Weekly&page='+str(page)
  rec=fetch(url,catalog/f'search_{page}.html')
  if rec.get('status')!=200 or not rec.get('complete'):break
  pages.append((rec,Path(rec['path'])))
  print('CATALOG',page,rec['bytes'],flush=True)
  time.sleep(.1)
 entries={}
 for rec,path in pages:
  assert sha(path)==rec['sha256']
  soup=BeautifulSoup(path.read_bytes(),'html.parser')
  for a in soup.select('a[href]'):
   url=urljoin('https://www.mufgresearch.com',a['href']);slug=urlsplit(url).path
   m=re.fullmatch(r'/fx/fx-weekly-(\d{1,2})-([a-z]+)-(20\d{2})/',slug)
   if not m:continue
   try:day=datetime.strptime(' '.join(m.groups()),'%d %B %Y').date()
   except ValueError:continue
   entries[url]=dict(source_url=url,publication_date=str(day),catalog_url=rec['url'])
 selected=[];missing=[]
 for item in planned:
  if item['release_at']is None:
   missing.append({**item,'reason':'no_original_initial_release'});continue
  release=pd.Timestamp(item['release_at']).tz_convert('America/New_York').date()
  eligible=[e for e in entries.values()if 1<=(release-datetime.fromisoformat(e['publication_date']).date()).days<=10]
  if not eligible:
   missing.append({**item,'reason':'no_non_template_publisher_report_before_release'});continue
  latest=max(e['publication_date']for e in eligible);chosen=[e for e in eligible if e['publication_date']==latest]
  if len(chosen)!=1:
   missing.append({**item,'reason':'ambiguous_latest_publisher_reports'});continue
  selected.append({**item,**chosen[0]})
 save(HERE/'catalog_selection.json',dict(entries=list(entries.values()),selected=selected,missing=missing,catalog_pages=len(pages),
  distinct_reports=len({e['source_url']for e in selected}),selection_before_document_numeric_values=True))
 assert len({e['source_url']for e in selected})<=42
 captures=[];cache={}
 probe=read(HERE/'probe_receipts.json')[1]
 for item in selected:
  url=item['source_url']
  if url in cache:rec=cache[url];reused=True
  elif url==probe['url']:
   assert sha(probe['path'])==probe['sha256'];rec=probe;reused=True
  else:rec=fetch(url,docs/(item['reference_period']+'.html'));reused=False
  cache[url]=rec;captures.append({**item,'receipt':rec,'reused':reused})
  save(HERE/'document_capture.json',dict(captures=captures,missing=missing,complete=False))
  print('DOCUMENT',item['reference_period'],rec.get('status'),rec.get('bytes'),flush=True)
  time.sleep(.1)
 save(HERE/'document_capture.json',dict(captures=captures,missing=missing,complete=True,new_source_requests=len(receipts),
  total_source_bytes=total,source_selection_complete=True,source_admission_pending=True))
 print('CAPTURE_COMPLETE',len(captures),len(missing),len(receipts),flush=True)

if __name__=='__main__':main()
