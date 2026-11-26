"""Native episode calls plus scalar source chronology, never an account engine."""
from pathlib import Path
import hashlib
import json
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.issuer_event_episodes import latest_issuer_episode_disclosures_at
from backtest.loaders.source_archive import read_capture_bytes
from verify_union import reference_rows

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):
    (HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False,default=lambda v:v.isoformat()if isinstance(v,pd.Timestamp)else str(v))+'\n')

def plan():
    targets=['CDNS.US','SNPS.US','GPN.US','FIS.US','OMC.US','IPG.US','SO.US','CAT.US','SRE.US']
    rows=[];cal=xcals.get_calendar('XNYS');reviews=read(HERE/'reviews.json')
    for r in reviews:
        if r['symbol']not in targets:continue
        at=pd.Timestamp(r['model_availability_assumption'])
        rows.extend([dict(symbol=r['symbol'],as_of=(at-pd.Timedelta(nanoseconds=1)).isoformat(),kind='before_disclosure'),dict(symbol=r['symbol'],as_of=at.isoformat(),kind='exact_disclosure')])
    for day in ['2025-05-30','2025-06-30','2025-07-31','2025-08-29','2025-09-30']:
        for symbol in targets:rows.append(dict(symbol=symbol,as_of=cal.session_close(pd.Timestamp(day)).isoformat(),kind='original_decision'))
    for one,two in [('CDNS.US','SNPS.US'),('GPN.US','FIS.US'),('OMC.US','IPG.US')]:
        own={s:max((r for r in reviews if r['symbol']==s),key=lambda r:r['model_availability_assumption'])for s in [one,two]}
        early,late=sorted(own,key=lambda s:own[s]['model_availability_assumption'])
        rows.append(dict(symbol=late,as_of=own[early]['model_availability_assumption'],kind='other_issuer_earlier_source'))
        rows.append(dict(symbol=early,as_of=own[late]['model_availability_assumption'],kind='other_issuer_later_source'))
    assert len(rows)==83
    return targets,rows

def expected_grouped(docs,links,assignments,symbol,clock):
    selected=reference_rows(docs,links,symbol,clock);grouped={}
    for event,(version,relation,known_at)in selected.items():
        if known_at is None:continue
        candidates=[r for r in links if r['event_id']==event and r['version_id']==version and pd.Timestamp(r['known_at']).isoformat()==known_at]
        assert len(candidates)==1;link=candidates[0]
        possible=[r for r in assignments if r['link_id']==link['link_id']and pd.Timestamp(r['assignment_known_at'])<=clock]
        if not possible:continue
        assignment=max(possible,key=lambda r:pd.Timestamp(r['assignment_known_at']))
        doc=next(r for r in docs if r['event_id']==event and r['version_id']==version)
        grouped.setdefault(assignment['episode_id'],[]).append((pd.Timestamp(doc['available_at']),event,assignment['event_role']))
    return grouped

def main():
    assert not(HERE/'episode_results.json').exists()
    frozen=read(HERE/'union_implementation_freeze.json')['owner_hashes']
    for p,h in frozen.items():assert sha(p)==h,p
    targets,clocks=plan()
    docs_raw=read(HERE/'union_documents.json');links_raw=read(HERE/'union_relations_counterfactual.json');metadata_raw=read(HERE/'union_episode_assignments_counterfactual.json')
    docs=pd.DataFrame(docs_raw);links=pd.DataFrame(links_raw);metadata=pd.DataFrame(metadata_raw)
    actual=pd.DataFrame(read(HERE/'union_relations_actual_review.json'));actual_metadata=pd.DataFrame(read(HERE/'union_episode_assignments_actual_review.json'))
    bodies={}
    for digest,path in read(HERE/'union_source_receipt_paths.json').items():
        body=read_capture_bytes(read(path));assert hashlib.sha256(body).hexdigest()==digest;bodies[digest]=body
    records=[];calls=0
    for case in clocks:
        symbol=case['symbol'];clock=pd.Timestamp(case['as_of'])
        d=docs[docs.symbol==symbol];l=links[links.symbol==symbol];m=metadata[metadata.symbol==symbol]
        ac=actual[actual.symbol==symbol];am=actual_metadata[actual_metadata.symbol==symbol]
        result=latest_issuer_episode_disclosures_at(d,l,bodies,m,symbol=symbol,as_of=clock);calls+=1
        real=latest_issuer_episode_disclosures_at(d,ac,bodies,am,symbol=symbol,as_of=clock);calls+=1
        assert real.empty and not result.attrs['operative_status_certified']and not result.attrs['coverage_complete']
        limited=d[pd.to_datetime(d.available_at,utc=True)<=clock]
        ll=l[(pd.to_datetime(l.known_at,utc=True)<=clock)&l.event_id.isin(limited.event_id)]
        mm=m[(pd.to_datetime(m.assignment_known_at,utc=True)<=clock)&m.link_id.isin(ll.link_id)]
        prefix=latest_issuer_episode_disclosures_at(limited,ll,bodies,mm,symbol=symbol,as_of=clock);calls+=1
        pd.testing.assert_frame_equal(result,prefix,check_dtype=False)
        grouped=expected_grouped(docs_raw,links_raw,metadata_raw,symbol,clock)
        assert set(result.episode_id)==set(grouped)
        for row in result.to_dict('records'):
            history=sorted(grouped[row['episode_id']]);time=max(r[0]for r in history);latest=[r for r in history if r[0]==time]
            assert row['known_history_event_ids']==[r[1]for r in history]
            assert row['latest_source_available_at']==time
            assert row['latest_event_id']==(latest[0][1]if len(latest)==1 else None)
            assert row['latest_event_role']==(latest[0][2]if len(latest)==1 else None)
        records.append(dict(symbol=symbol,as_of=clock.isoformat(),clock_kind=case['kind'],episodes=result.to_dict('records'),attributes=result.attrs,actual_historical_episode_admissions=0,future_prefix_exact=True,source_clock_reference_exact=True))
    assert calls==249
    original=[r for r in records if r['clock_kind']=='original_decision']
    roles={symbol:[{e['episode_id']:e['latest_event_role']for e in r['episodes']}for r in original if r['symbol']==symbol]for symbol in targets}
    for symbol,episode,old,new in [
        ('CDNS.US','CDNS_BIS_China_letter_20250523','BIS_ECCN_3D991_3E991_China_license_letter_impact_uncertain','BIS_May23_license_requirements_rescinded_access_restoration_in_process'),
        ('SNPS.US','SNPS_BIS_China_letter_20250529','BIS_letter_new_China_export_restrictions_impact_under_assessment','BIS_May29_export_restrictions_rescinded_impact_still_assessed')]:
        assert [r.get(episode)for r in roles[symbol]]==[old,old,new,new,new]
    assert roles['SO.US']==[{},{},{},{},{}]
    # Sep30 primary filings were available only after the original exchange close.
    assert roles['OMC.US']==roles['IPG.US']==[{},{},{},{},{}]
    for symbol in ['GPN.US','FIS.US']:
        assert not roles[symbol][0]and not roles[symbol][1]
        assert all('GPN_FIS_Worldpay_Issuer_HSR_202507'in r for r in roles[symbol][2:])
    assert [bool(r)for r in roles['CAT.US']]==[False,False,False,True,True]
    assert set(roles['SRE.US'][-1])=={'SRE_SDGandE_SB254_wildfire_202509','SRE_SI_KKR_selldown_202509'}
    for p,h in frozen.items():assert sha(p)==h,p
    save('native_episode_snapshots.json',records)
    save('episode_results.json',dict(native_episode_entry_calls=calls,underlying_event_reads_delegated_not_double_counted=True,company_clock_checks=len(records),future_prefix_comparisons=len(records),scalar_source_clock_comparisons=len(records),original_decision_roles=roles,actual_historical_episode_admissions=0,operative_status_certified=False,new_FA=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('NATIVE_EPISODES_VERIFIED',calls,len(records),flush=True)

if __name__=='__main__':main()
