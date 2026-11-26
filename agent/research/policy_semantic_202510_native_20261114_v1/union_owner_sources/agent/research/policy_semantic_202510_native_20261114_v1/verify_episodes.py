"""Check native grouped news without upgrading conditional milestones."""
from pathlib import Path
import hashlib,json
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.issuer_event_episodes import latest_issuer_episode_disclosures_at
from backtest.loaders.source_archive import read_capture_bytes
from verify_union import reference_rows

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(HERE/n).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False,default=lambda v:v.isoformat()if isinstance(v,pd.Timestamp)else str(v))+'\n')

def expected(docs,links,assignments,symbol,clock):
    selected=reference_rows(docs,links,symbol,clock);groups={}
    for event,(version,relation,known_at)in selected.items():
        if known_at is None:continue
        eligible=[r for r in links if r['event_id']==event and r['version_id']==version and pd.Timestamp(r['known_at']).isoformat()==known_at]
        assert len(eligible)==1;link=eligible[0]
        candidates=[r for r in assignments if r['link_id']==link['link_id']and pd.Timestamp(r['assignment_known_at'])<=clock]
        if not candidates:continue
        a=max(candidates,key=lambda r:pd.Timestamp(r['assignment_known_at']))
        d=next(r for r in docs if r['event_id']==event and r['version_id']==version)
        groups.setdefault(a['episode_id'],[]).append((pd.Timestamp(d['available_at']),event,a['event_role']))
    return groups

def main():
    assert not(HERE/'episode_results.json').exists()
    frozen=read(HERE/'union_implementation_freeze.json')['owner_hashes']
    for p,h in frozen.items():assert sha(p)==h,p
    targets=['HBAN.US','CDAY.US','SWKS.US','QRVO.US','PPL.US','OMC.US','IPG.US','SRE.US','CAT.US']
    reviews=read(HERE/'reviews.json');cal=xcals.get_calendar('XNYS');cases=[]
    for r in reviews:
        if r['symbol']not in targets:continue
        at=pd.Timestamp(r['model_availability_assumption'])
        for label,t in [('before_disclosure',at-pd.Timedelta(nanoseconds=1)),('exact_disclosure',at)]:
            cases.append(dict(symbol=r['symbol'],as_of=t.isoformat(),kind=label))
    for day in ['2025-09-30','2025-10-31']:
        for s in targets:cases.append(dict(symbol=s,as_of=cal.session_close(pd.Timestamp(day)).isoformat(),kind='original_decision'))
    pair={s:next(r for r in reviews if r['symbol']==s)for s in ['SWKS.US','QRVO.US']}
    early,late=sorted(pair,key=lambda s:pair[s]['model_availability_assumption'])
    for symbol,t in [(late,pair[early]['model_availability_assumption']),(early,pair[late]['model_availability_assumption'])]:
        cases.append(dict(symbol=symbol,as_of=t,kind='other_issuer_clock'))
    assert len(cases)==36
    dr=read(HERE/'union_documents.json');lr=read(HERE/'union_relations_counterfactual.json');mr=read(HERE/'union_episode_assignments_counterfactual.json')
    docs,links,metadata=map(pd.DataFrame,[dr,lr,mr]);actual=pd.DataFrame(read(HERE/'union_relations_actual_review.json'));am=pd.DataFrame(read(HERE/'union_episode_assignments_actual_review.json'))
    bodies={}
    for digest,p in read(HERE/'union_source_receipt_paths.json').items():
        body=read_capture_bytes(read(p));assert hashlib.sha256(body).hexdigest()==digest;bodies[digest]=body
    records=[];calls=0
    for case in cases:
        s=case['symbol'];clock=pd.Timestamp(case['as_of']);d=docs[docs.symbol==s];l=links[links.symbol==s];m=metadata[metadata.symbol==s]
        result=latest_issuer_episode_disclosures_at(d,l,bodies,m,symbol=s,as_of=clock);calls+=1
        real=latest_issuer_episode_disclosures_at(d,actual[actual.symbol==s],bodies,am[am.symbol==s],symbol=s,as_of=clock);calls+=1
        assert real.empty and not result.attrs['operative_status_certified']and not result.attrs['coverage_complete']
        dd=d[pd.to_datetime(d.available_at,utc=True)<=clock];ll=l[(pd.to_datetime(l.known_at,utc=True)<=clock)&l.event_id.isin(dd.event_id)]
        mm=m[(pd.to_datetime(m.assignment_known_at,utc=True)<=clock)&m.link_id.isin(ll.link_id)]
        prefix=latest_issuer_episode_disclosures_at(dd,ll,bodies,mm,symbol=s,as_of=clock);calls+=1
        pd.testing.assert_frame_equal(result,prefix,check_dtype=False)
        grouped=expected(dr,lr,mr,s,clock);assert set(result.episode_id)==set(grouped)
        for row in result.to_dict('records'):
            history=sorted(grouped[row['episode_id']]);at=max(x[0]for x in history);last=[x for x in history if x[0]==at]
            assert row['known_history_event_ids']==[x[1]for x in history]
            assert row['latest_source_available_at']==at
            assert row['latest_event_id']==(last[0][1]if len(last)==1 else None)
            assert row['latest_event_role']==(last[0][2]if len(last)==1 else None)
        records.append(dict(**case,episodes=result.to_dict('records'),attributes=result.attrs,actual_historical_episode_admissions=0,future_prefix_exact=True,scalar_source_reference_exact=True))
    assert calls==108
    octrows={r['symbol']:r for r in records if r['kind']=='original_decision'and r['as_of'].startswith('2025-10-31')}
    newroles={r['symbol']:r['event_role']for r in reviews if r['episode_id']}
    for symbol in ['HBAN.US','CDAY.US','SWKS.US','QRVO.US']:
        assert newroles[symbol]in {e['latest_event_role']for e in octrows[symbol]['episodes']}
    for symbol in ['OMC.US','IPG.US','PPL.US']:
        newids={r['event_id']for r in reviews if r['symbol']==symbol}
        assert all(e['latest_event_id']not in newids for e in octrows[symbol]['episodes'])
    for p,h in frozen.items():assert sha(p)==h,p
    save('native_episode_snapshots.json',records)
    save('episode_results.json',dict(native_episode_entry_calls=calls,underlying_delegated_reads_not_double_counted=True,company_clock_checks=len(records),future_prefix_comparisons=len(records),scalar_source_comparisons=len(records),
        actual_historical_episode_admissions=0,operative_status_certified=False,coverage_complete=False,new_FA=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('NATIVE_OCTOBER_EPISODES_VERIFIED',calls,len(records),flush=True)

if __name__=='__main__':main()
