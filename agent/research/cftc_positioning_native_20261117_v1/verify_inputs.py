"""Independent csv/Decimal/lxml/calendar audit; no native input functions."""
import csv,io,json,re,zipfile
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
from lxml import html
import exchange_calendars as xcals
import pandas as pd
from common import HERE,read,save,sha

def main():
 out=HERE/'runtime/inputs_recent';native=pd.read_csv(out/'positions.csv',dtype=str).set_index('report_date')
 special=pd.read_csv(out/'special_publications.csv',dtype=str).set_index('report_date')
 rows={};dependencies={};count_cells=0
 for r in read(HERE/'download_receipts.json'):
  assert sha(r['path'])==r['sha256'];dependencies[r['path']]=r['sha256']
  with zipfile.ZipFile(r['path'])as z:
   records=csv.DictReader(io.StringIO(z.read('annual.txt').decode('utf-8')))
   for record in records:
    if record['CFTC Contract Market Code'].strip()!='13874A':continue
    day=record['As of Date in Form YYYY-MM-DD'].strip()
    if day>'2026-08-31':continue
    assert day not in rows
    name=record['Market and Exchange Names'].strip();assert 'E-MINI S&P 500'in name
    oi=Decimal(record['Open Interest (All)'].replace(',','').strip())
    long=Decimal(record['Noncommercial Positions-Long (All)'].replace(',','').strip())
    short=Decimal(record['Noncommercial Positions-Short (All)'].replace(',','').strip())
    assert oi>0 and oi==oi.to_integral()and 0<=long<=oi and 0<=short<=oi
    expected=native.loc[day]
    assert expected.market_code=='13874A'and expected.market_name==name and expected.source_status=='known'
    for field,value in [('open_interest',oi),('noncommercial_long',long),('noncommercial_short',short),('noncommercial_net',long-short)]:
     assert Decimal(expected[field])==value,(day,field);count_cells+=1
    assert expected.content_sha256==r['sha256']and expected.source_url==r['url']
    rows[day]=dict(net=long-short,url=r['url'],sha256=r['sha256'])
 assert len(rows)==len(native)==243
 source=next(x for x in read(HERE/'source_receipts.json')if x['name']=='cftc_announcements')
 tree=html.fromstring(Path(source['path']).read_bytes());events={};source_versions=0
 text=lambda n:' '.join(n.text_content().split())
 def add(day,publish):events[day]=max(events.get(day,publish),publish)
 def date(cell):return datetime.strptime(re.search(r'\d{2}/\d{2}/\d{4}',cell)[0],'%m/%d/%Y').date()
 for table in tree.xpath('//table'):
  cells=[[text(x)for x in tr.xpath('./th|./td')]for tr in table.xpath('.//tr')]
  if not cells or cells[0]!=['COT Report Date','Original Publish Date','New Publish Date']:continue
  source_versions+=1
  for line in cells[1:]:add(date(line[0]),date(line[2]))
 assert source_versions==2
 # Independent paragraph grouping, rather than the native flattened heading scan.
 ion=0
 for paragraph in tree.xpath('//p'):
  value=text(paragraph);head=re.match(r'(March \d{1,2}, 2023|February \d{1,2}, 2023):',value)
  original=re.search(r'originally scheduled to be published on ([A-Za-z]+ \d{1,2}, 2023)',value)
  if not head or not original:continue
  publish=datetime.strptime(head[1],'%B %d, %Y').date()
  planned=datetime.strptime(original[1],'%B %d, %Y').date()
  assert planned.weekday()==4;add(planned-timedelta(days=3),publish);ion+=1
 assert ion==7 and len(events)==len(special)==24
 for day,publish in events.items():
  record=special.loc[str(day)];assert record.publication_date_bound==str(publish)
  assert record.content_sha256==source['sha256']
 deadlines={}
 for day,record in rows.items():
  asof=datetime.fromisoformat(day).date()
  normal=datetime.combine(asof+timedelta(days=10),datetime.min.time(),tzinfo=ZoneInfo('America/New_York'))+timedelta(hours=16,minutes=30)
  extra=events.get(asof)
  if extra:
   observed=datetime.combine(extra+timedelta(days=1),datetime.min.time(),tzinfo=ZoneInfo('America/New_York'))+timedelta(hours=1)
   deadline=max(normal,observed)
  else:
   assert not(datetime(2023,1,31).date()<=asof<=datetime(2023,3,14).date()or datetime(2025,9,30).date()<=asof<=datetime(2026,1,20).date())
   deadline=normal
  deadlines[day]=deadline.astimezone(timezone.utc)
 states=pd.read_csv(out/'cftc_states.csv');budget=pd.read_csv(out/'budget_schedule.csv',float_precision='round_trip')
 old_clocks=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
 venue=xcals.get_calendar('XNYS',start='2023-03-01',end='2026-09-01')
 proof=[];counts=dict(known_states=0,hot_states=0,cool_states=0,unknown_states=0)
 for state,b in zip(states.itertuples(index=False),budget.itertuples(index=False),strict=True):
  day=datetime.fromisoformat(state.decision).date();close=venue.session_close(pd.Timestamp(day)).to_pydatetime()
  assert close==pd.Timestamp(state.decision_at).to_pydatetime()
  original=pd.Timestamp(old_clocks[state.decision]['asof']).to_pydatetime();assert original==close+timedelta(minutes=5)
  assert not any(close<t<=original for t in deadlines.values())
  available=[d for d,t in deadlines.items()if t<=close];latest=max(available)
  age=(day-datetime.fromisoformat(latest).date()).days
  assert state.report_date==latest and state.age_days==age
  assert pd.Timestamp(state.available_at).to_pydatetime()==deadlines[latest]
  net=rows[latest]['net'];assert Decimal(str(state.noncommercial_net))==net
  known=age<=21 and net!=0;high=net<0
  assert bool(state.state_known)==known
  if known:
   counts['known_states']+=1;counts['hot_states'if high else'cool_states']+=1
   assert state.status=='known'and str(state.risk_high).lower()==str(high).lower()
   candidate=.5 if high else 1.;control=1.
  else:
   counts['unknown_states']+=1;assert state.status=='unknown_stale_report'
   candidate=control=float(b.adaptive)
  assert b.decision==state.decision and b.baseline==b.adaptive and b.cot_switch==candidate and b.full_control==control
  proof.append(dict(decision=state.decision,report_date=latest,modeled_available=str(deadlines[latest]),age=age,
   net=int(net),known=known,risk_high=bool(high)if known else None,candidate_budget=candidate,control_budget=control))
 assert counts=={k:read(HERE/'screen_summary.json')[k]for k in counts}
 assert counts==dict(known_states=39,hot_states=35,cool_states=4,unknown_states=3)
 original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
 for path,digest in original.items():assert sha(path)==digest,path
 save(HERE/'independent_input_verification.json',dict(at=datetime.now(timezone.utc).isoformat(),
  source_weekly_observations=243,exact_integer_count_and_net_cells=count_cells,postponement_bindings=24,
  independent_2023_ION_paragraphs=7,independent_2025_schedule_versions=2,monthly_states=42,**counts,
  original_closeplus5_same_information_sets=True,native_functions_called=0,budget_cells_verified=84,
  source_dependencies=dependencies,original14financial_files_exact=original,decision_proof=proof,
  modeled_clock_not_historical_firstseen_certification=True,goal_complete=False))
 print('INDEPENDENT_CFTC_INPUTS_VERIFIED',len(rows),count_cells,len(events),counts,flush=True)

if __name__=='__main__':main()
