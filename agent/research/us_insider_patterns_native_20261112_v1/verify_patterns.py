"""Independent stdlib raw-source/annual-state/window arithmetic;no PnL simulator."""
from common import HERE,read,save,sha
from collections import defaultdict,Counter
from datetime import datetime,date,time,timedelta,timezone
from zoneinfo import ZoneInfo
from decimal import Decimal,InvalidOperation
import csv,io,zipfile,math
import pandas as pd
from dateutil.relativedelta import relativedelta
NY=ZoneInfo('America/New_York');UTC=timezone.utc

def parsed(text):
 try:
  d=datetime.strptime(text,'%d-%b-%Y')
  return d if datetime(1677,9,22)<=d<=datetime(2262,4,11) else None
 except (ValueError,TypeError):return None

def positive(text):
 try:v=Decimal(text);return v.is_finite() and v>0
 except (InvalidOperation,ValueError):return False

def key(r):return (r.ACCESSION_NUMBER,str(r.NONDERIV_TRANS_SK))
def normalize(r):return (r.ISSUERCIK,r.TRANS_CODE,r.filing_date.to_pydatetime(),r.available_at.to_pydatetime(),tuple(r.owner_ids),None if pd.isna(r.transaction_date) else r.transaction_date.to_pydatetime(),bool(r.valid_timing_trade),bool(r.before_history_start))

def main():
 p=read(HERE/'pattern_audit_plan.json')
 for path,h in p['dependencies'].items():assert sha(path)==h,path
 prior=HERE.parent/'us_insider_inputs_native_20261112_v1';records=read(HERE/'capture_2019_receipts.json')+read(prior/'warmup_receipts.json')+read(prior/'archive_receipts.json')
 native=pd.read_parquet(HERE/'runtime/pattern_events.parquet');amended=pd.read_parquet(HERE/'runtime/pattern_amendments.parquet')
 rawkeys={key(r):normalize(r) for r in native.itertuples(index=False)};assert len(rawkeys)==len(native)
 amkeys={r.ACCESSION_NUMBER:(r.ISSUERCIK,tuple(r.owner_ids),r.filing_date.to_pydatetime(),r.available_at.to_pydatetime()) for r in amended.itertuples(index=False)}
 total=Counter();checked=0
 for item in records:
  receipt=item['receipt'];assert sha(receipt['path'])==receipt['sha256']
  with zipfile.ZipFile(receipt['path']) as z:
   def rows(name):return csv.DictReader(io.TextIOWrapper(z.open(name),encoding='utf-8'),delimiter='\t')
   sub={r['ACCESSION_NUMBER']:r for r in rows('SUBMISSION.tsv')};total['submissions']+=len(sub)
   owners=defaultdict(set)
   for r in rows('REPORTINGOWNER.tsv'):owners[r['ACCESSION_NUMBER']].add(r['RPTOWNERCIK'].zfill(10));total['reporting_owner_rows']+=1
   for acc,r in sub.items():
    if r['DOCUMENT_TYPE']=='4/A':
     filing=parsed(r['FILING_DATE']);clock=(datetime.combine(filing.date(),time(23,59,59,999000),tzinfo=NY)+timedelta(hours=1)).astimezone(UTC)
     value=(r['ISSUERCIK'].zfill(10),tuple(sorted(owners[acc])),filing,clock)
     assert amkeys.pop(acc)==value;total['amendments']+=1
   for r in rows('NONDERIV_TRANS.tsv'):
    total['nonderivative_transactions']+=1;s=sub[r['ACCESSION_NUMBER']]
    if s['DOCUMENT_TYPE']!='4' or r['TRANS_CODE'] not in {'P','S'}:continue
    filing=parsed(s['FILING_DATE']);clock=(datetime.combine(filing.date(),time(23,59,59,999000),tzinfo=NY)+timedelta(hours=1)).astimezone(UTC)
    d=parsed(r['TRANS_DATE']);ids=tuple(sorted(owners[r['ACCESSION_NUMBER']]))
    valid=bool(d is not None and d<=filing and positive(r['TRANS_SHARES']) and r['TRANS_ACQUIRED_DISP_CD']==('A' if r['TRANS_CODE']=='P' else 'D') and len(ids)==1)
    value=(s['ISSUERCIK'].zfill(10),r['TRANS_CODE'],filing,clock,ids,d,valid,bool(d and d<datetime(2019,1,1)))
    assert rawkeys.pop((r['ACCESSION_NUMBER'],r['NONDERIV_TRANS_SK']))==value
    checked+=1;total['invalid_or_joint_PS_rows']+=not valid
  print('RAW_VERIFIED',item['quarter'],flush=True)
 assert not rawkeys and not amkeys;summary=read(HERE/'family_summary.json')['counts']
 for k in total:assert summary[k]==total[k],(k,summary[k],total[k])
 assert summary['original_coded_PS_rows']==checked==903473
 # All independent timing rows have now been checked against original raw TSVs.
 events=[normalize(r) for r in native.itertuples(index=False)];amends=[(r.ISSUERCIK,tuple(r.owner_ids),r.filing_date.to_pydatetime(),r.available_at.to_pydatetime()) for r in amended.itertuples(index=False)]
 actor_taint={};issuer_taint={}
 def earliest(mapping,key,value):mapping[key]=min(mapping.get(key,value),value)
 for issuer,code,filing,clock,ids,d,valid,before in events:
  if not valid:
   if not ids:earliest(issuer_taint,issuer,clock)
   for actor in ids:earliest(actor_taint,actor,clock)
 for issuer,ids,filing,clock in amends:
  if not ids:earliest(issuer_taint,issuer,clock)
  for actor in ids:earliest(actor_taint,actor,clock)
 for issuer,code,filing,clock,ids,d,valid,before in events:
  if issuer in issuer_taint:
   for actor in ids:earliest(actor_taint,actor,max(clock,issuer_taint[issuer]))
 states=pd.read_parquet(HERE/'runtime/actor_states.parquet');observed={(r.actor,int(r.year)):r for r in states.itertuples(index=False)};expected={};previous={}
 for y in range(2022,2027):
  cutoff=datetime(y,1,1,tzinfo=NY).astimezone(UTC);actors=set();months=defaultdict(set)
  for issuer,code,filing,clock,ids,d,valid,before in events:
   if clock>cutoff:continue
   actors.update(ids)
   if valid and not before and y-3<=d.year<y:months[ids[0],d.year].add(d.month)
  for actor in actors:
   sets=[months[actor,j] for j in range(y-3,y)];complete=all(sets);common=set.intersection(*sets) if complete else set();old=previous.get(actor)
   if actor in actor_taint and actor_taint[actor]<=cutoff:status,basis,reason='unknown',None,'known_unresolved_history'
   elif complete:status,basis,reason=('routine' if common else 'nonroutine'),y,'three_active_years'
   elif old and old[0]!='unknown':status,basis,reason=old[0],old[1],'carry_last_observed_classification'
   else:status,basis,reason='unknown',None,'insufficient_observed_history'
   previous[actor]=status,basis;expected[actor,y]=status
   r=observed.pop((actor,y));assert r.status==status and r.reason==reason and r.active_years==sum(bool(s) for s in sets) and list(r.common_months)==sorted(common)
   assert (pd.isna(r.basis_year) if basis is None else r.basis_year==basis) and r.available_at.to_pydatetime()==cutoff
 assert not observed
 values=pd.read_parquet(HERE/'runtime/issuer_counts.parquet');v={(r.decision.to_pydatetime(),r.issuer):r for r in values.itertuples(index=False)};windows=read(HERE/'pattern_input_summary.json')['windows'];countchecks=0
 issuers=sorted(set(values.issuer))
 for w in windows:
  d=datetime.fromisoformat(w['decision']);cutoff=datetime.combine(d.date(),time(16),tzinfo=NY).astimezone(UTC)
  end=d.replace(day=1)-timedelta(days=1);start=end-relativedelta(months=3)+timedelta(days=1)
  assert str(start.date())==w['window_start'] and str(end.date())==w['window_end']
  blocked={issuer for issuer,ids,filing,clock in amends if filing>=start and clock<=cutoff}
  blocked.update(issuer for issuer,clock in issuer_taint.items() if clock<=cutoff)
  selected=defaultdict(list)
  for row in events:
   issuer,code,filing,clock,ids,td,valid,before=row
   if code=='P' and start<=filing<=end and clock<=cutoff:selected[issuer].append(row)
  for issuer in issuers:
   uncertainty=set();buyers=set();filtered=set()
   if issuer in blocked:uncertainty.add('unresolved_issuer_amendment')
   for _,_,_,_,ids,td,valid,before in selected[issuer]:
    if not valid or before:uncertainty.add('uncertain_purchase_row');continue
    actor=ids[0]
    if actor in actor_taint and actor_taint[actor]<=cutoff:uncertainty.add('known_unresolved_actor');continue
    state=expected.get((actor,td.year),'unknown')
    if state=='unknown':uncertainty.add('unclassified_purchase_actor');continue
    buyers.add(actor)
    if state=='nonroutine':filtered.add(actor)
   actual=v.pop((d,issuer));assert actual.uncertainty=='|'.join(sorted(uncertainty))
   if uncertainty:assert pd.isna(actual.nonroutine_buyers) and pd.isna(actual.classified_buyers)
   else:assert actual.nonroutine_buyers==len(filtered) and actual.classified_buyers==len(buyers)
   countchecks+=1
 assert not v
 save(HERE/'independent_pattern_verification.json',dict(raw_archives_checked=31,raw_source_rows_checked=sum(total[k] for k in ['submissions','reporting_owner_rows','nonderivative_transactions']),raw_original_coded_PS_rows_checked=checked,raw_amendment_metadata_checked=len(amended),annual_actor_states_checked=len(states),issuer_count_cells_checked=countchecks,filing_windows_checked=len(windows),all_match=True,independent_implementation_not_independent_source=True,no_financial_returns_computed=True))
 print('INDEPENDENT_PATTERN_VERIFICATION_COMPLETE',checked,len(states),countchecks,flush=True)

if __name__=='__main__':main()
