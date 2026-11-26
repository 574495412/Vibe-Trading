"""Source admission and native cycle inputs; no prices, labels or NAV model."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib,json,shutil
from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
from src.quantlib.fomc_cycle import fomc_cycle_at

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(HERE/n).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

GROUPS=[
('schedule_2023.html','2022-06-24 14:00:00',
 ['2023-02-01','2023-03-22','2023-05-03','2023-06-14','2023-07-26','2023-09-20','2023-11-01','2023-12-13','2024-01-31'],
 ['January 31-February 1','March 21-22','May 2-3','June 13-14','July 25-26','September 19-20','October 31-November 1','December 12-13','January 30-31, 2024']),
('schedule_2024.html','2023-06-23 11:30:00',
 ['2024-01-31','2024-03-20','2024-05-01','2024-06-12','2024-07-31','2024-09-18','2024-11-07','2024-12-18','2025-01-29'],
 ['January 30-31','March 19-20','April 30-May 1','June 11-12','July 30-31','September 17-18','November 6-7','December 17-18','January 28-29, 2025']),
('schedule_2025_2026.html','2024-08-09 13:30:00',
 ['2025-01-29','2025-03-19','2025-05-07','2025-06-18','2025-07-30','2025-09-17','2025-10-29','2025-12-10','2026-01-28','2026-03-18','2026-04-29','2026-06-17','2026-07-29','2026-09-16','2026-10-28','2026-12-09','2027-01-27'],
 ['Tuesday, January 28, and Wednesday, January 29','Tuesday, March 18, and Wednesday, March 19','Tuesday, May 6, and Wednesday, May 7','Tuesday, June 17, and Wednesday, June 18','Tuesday, July 29, and Wednesday, July 30','Tuesday, September 16, and Wednesday, September 17','Tuesday, October 28, and Wednesday, October 29','Tuesday, December 9, and Wednesday, December 10','Tuesday, January 27, and Wednesday, January 28','Tuesday, March 17, and Wednesday, March 18','Tuesday, April 28, and Wednesday, April 29','Tuesday, June 16, and Wednesday, June 17','Tuesday, July 28, and Wednesday, July 29','Tuesday, September 15, and Wednesday, September 16','Tuesday, October 27, and Wednesday, October 28','Tuesday, December 8, and Wednesday, December 9','Tuesday, January 26, and Wednesday, January 27, 2027']),
]

def source_rows():
    receipts={Path(r['path']).name:r for r in read(HERE/'source_receipts.json')};rows=[]
    for filename,published,dates,evidence in GROUPS:
        receipt=receipts[filename];assert sha(receipt['path'])==receipt['sha256']
        text=BeautifulSoup(Path(receipt['path']).read_text(),'html.parser').select_one('#article').get_text(' ',strip=True)
        when=pd.Timestamp(published,tz='America/New_York');assert when.strftime('%Z')=='EDT'
        for date,fragment in zip(dates,evidence,strict=True):
            assert fragment in text,(filename,fragment)
            rows.append(dict(meeting_id='FOMC_'+date[:7],version_id=receipt['sha256'][:16],meeting_date=date,
                published_at=when.tz_convert('UTC').isoformat(),available_at=(when+pd.Timedelta(hours=1)).tz_convert('UTC').isoformat(),
                source_url=receipt['url'],content_sha256=receipt['sha256'],source_evidence=fragment))
    assert len(rows)==35 and len({r['meeting_id']for r in rows})==33
    for name in {r['meeting_id']for r in rows}:
        assert len({r['meeting_date']for r in rows if r['meeting_id']==name})==1
    return rows

def scalar(rows,clock):
    day=clock.tz_convert('America/New_York').date();known={}
    for row in sorted(rows,key=lambda r:r['available_at']):
        if pd.Timestamp(row['published_at'])<=clock and pd.Timestamp(row['available_at'])<=clock:known[row['meeting_id']]=row
    choices=[]
    for r in known.values():
        meeting=pd.Timestamp(r['meeting_date']).date();left,right=sorted([meeting,day]);n=0
        while left<right:
            n+=left.weekday()<5;left+=timedelta(days=1)
        offset=n if day>=meeting else -n
        if offset>=-6:choices.append((meeting,offset,r))
    if not choices:return None,None,None
    meeting,offset,row=max(choices,key=lambda x:x[0])
    return row['meeting_id'],offset if offset<=33 else None,((offset+1)//5 in [0,2,4,6])if offset<=33 else None

def main():
    assert not(HERE/'prepared.json').exists()
    frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    protocol=read(HERE/'protocol.json');rows=source_rows();table=pd.DataFrame(rows);save('schedule_documents.json',rows)
    facts=HERE.parent/'macro_news_native_20261112_v1/runtime/fed_rate_facts.csv';actual=pd.read_csv(facts)
    published=pd.to_datetime(actual.published_at,utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
    dates=set(published[(published>='2023-01-01')&(published<='2026-09-30')]);assert len(dates)==30
    assert dates=={r['meeting_date']for r in rows if '2023-01-01'<=r['meeting_date']<='2026-09-30'}
    save('source_schedule_admission.json',dict(schedule_versions=35,unique_meetings=33,all_source_fragments_exact=True,statement_dates_independently_matched=30,
        no_unannounced_meetings_added=True,calendar_completeness_scope='Three exact dated annual announcements only;unreported later revisions remain uncertified',first_seen_certified=False,actual_statement_facts_sha256=sha(facts)))
    cal=xcals.get_calendar('XNYS');days=cal.sessions_in_range('2023-03-31','2026-09-30')
    monthly=protocol['monthly'];executions=sorted(monthly);states=[];last=None;expanded=set(executions);future_days=0
    for day in days:
        clock=cal.session_close(day);value=fomc_cycle_at(table,as_of=clock)
        ref=scalar(rows,clock);assert (value['meeting_id'],value['cycle_day'],value['even'])==ref,(day,value,ref)
        subset=table[pd.to_datetime(table.available_at,utc=True)<=clock]
        assert fomc_cycle_at(subset,as_of=clock)==value
        if len(subset)<len(table):
            altered=table.copy();mask=pd.to_datetime(altered.available_at,utc=True)>clock
            altered.loc[mask,'meeting_date']=[(pd.Timestamp(d)+pd.offsets.BDay(2)).strftime('%Y-%m-%d')for d in altered.loc[mask,'meeting_date']]
            assert fomc_cycle_at(altered,as_of=clock)==value;future_days+=1
        phase=(value['known'],value['even'])
        if last is not None and phase!=last and day<days[-1]:expanded.add(str(cal.next_session(day).date()))
        last=phase;states.append(dict(decision=str(day.date()),as_of=clock.isoformat(),**value))
    assert len(states)==878
    lookup={r['decision']:r for r in states};schedule={p:{}for p in protocol['policies']if p!='baseline'}
    for execution in sorted(expanded):
        day=pd.Timestamp(execution);decision=str(cal.previous_session(day).date());phase=lookup[decision]
        anchor=max(e for e in executions if e<=execution);budget=monthly[anchor][1]
        gross=dict(calendar_control=budget,mean_budget=.75*budget,
            cycle_blend=budget*(.5+.5*int(phase['even']))if phase['known']else budget,
            cycle_only=budget*int(phase['even'])if phase['known']else budget)
        for policy,g in gross.items():schedule[policy][execution]=[decision,anchor,execution in monthly,g]
    save('native_cycle_states.json',states)
    save('prepared.json',dict(monthly=monthly,expanded_executions=sorted(expanded),schedules=schedule,
        native_cycle_states=878,native_full_and_prefix_calls=1756,native_actual_future_perturbation_calls=future_days,
        scalar_calendar_checks=878,actual_future_source_days=future_days,new_factor_analysis_calls=0,new_accounts=0))
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    print('NATIVE_CYCLE_INPUTS',len(states),len(expanded),future_days,flush=True)

if __name__=='__main__':main()
