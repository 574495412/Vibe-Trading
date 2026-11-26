"""Actual native episode reads and independent chronological metadata checks."""
from pathlib import Path
import hashlib
import json

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_episodes import latest_issuer_episode_disclosures_at
from backtest.loaders.source_archive import read_capture_bytes
from verify_union import reference_rows

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False,
    default=lambda v:v.isoformat()if isinstance(v,pd.Timestamp)else str(v))+'\n')


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    frozen=read(HERE/'union_implementation_freeze.json')['owner_hashes']
    for p,h in frozen.items():assert sha(p)==h,p
    docs_raw=read(HERE/'union_documents.json');links_raw=read(HERE/'union_relations_counterfactual.json')
    metadata_raw=read(HERE/'union_episode_assignments_counterfactual.json')
    docs=pd.DataFrame(docs_raw);links=pd.DataFrame(links_raw);metadata=pd.DataFrame(metadata_raw)
    actual=pd.DataFrame(read(HERE/'union_relations_actual_review.json'))
    actual_metadata=pd.DataFrame(read(HERE/'union_episode_assignments_actual_review.json'))
    bodies={}
    for digest,path in read(HERE/'union_source_receipt_paths.json').items():
        body=read_capture_bytes(read(path));assert hashlib.sha256(body).hexdigest()==digest;bodies[digest]=body
    clocks=[];cal=xcals.get_calendar('XNYS')
    targets=['OXY.US','ALK.US','WM.US','CVX.US','HES.US']
    for r in read(HERE/'reviews.json'):
        if r['symbol']not in targets or not r['episode_id']:continue
        at=pd.Timestamp(r['model_availability_assumption'])
        clocks.extend([(r['symbol'],at-pd.Timedelta(nanoseconds=1),'before_disclosure'),
                       (r['symbol'],at,'exact_disclosure')])
    for day in ['2024-03-28','2024-06-28','2024-07-31','2024-08-30','2024-09-30']:
        for symbol in targets:clocks.append((symbol,cal.session_close(pd.Timestamp(day)),'original_decision'))
    by_symbol={r['symbol']:r for r in read(HERE/'reviews.json')if r['symbol']in {'CVX.US','HES.US'}}
    clocks.append(('HES.US',pd.Timestamp(by_symbol['CVX.US']['model_availability_assumption']),'other_issuer_disclosure_only'))
    clocks.append(('CVX.US',pd.Timestamp(by_symbol['HES.US']['model_availability_assumption']),'other_issuer_later_disclosure'))
    assert len(clocks)==41
    records=[];calls=0
    for symbol,clock,kind in clocks:
        d=docs[docs.symbol==symbol];l=links[links.symbol==symbol];m=metadata[metadata.symbol==symbol]
        ac=actual[actual.symbol==symbol];am=actual_metadata[actual_metadata.symbol==symbol]
        result=latest_issuer_episode_disclosures_at(d,l,bodies,m,symbol=symbol,as_of=clock);calls+=1
        real=latest_issuer_episode_disclosures_at(d,ac,bodies,am,symbol=symbol,as_of=clock);calls+=1
        assert real.empty and not result.attrs['operative_status_certified'] and not result.attrs['coverage_complete']
        limited=d[pd.to_datetime(d.available_at,utc=True)<=clock]
        ll=l[(pd.to_datetime(l.known_at,utc=True)<=clock)&l.event_id.isin(limited.event_id)]
        mm=m[(pd.to_datetime(m.assignment_known_at,utc=True)<=clock)&m.link_id.isin(ll.link_id)]
        prefix=latest_issuer_episode_disclosures_at(limited,ll,bodies,mm,symbol=symbol,as_of=clock);calls+=1
        pd.testing.assert_frame_equal(result,prefix,check_dtype=False)
        # Source rows and selected annotation IDs are independently chosen;
        # no source-body parsing or episode API is used for this reference.
        selected=reference_rows(docs_raw,links_raw,symbol,clock);grouped={}
        for event,(version,relation,known_at)in selected.items():
            if known_at is None:continue
            possible=[r for r in links_raw if r['event_id']==event and r['version_id']==version and pd.Timestamp(r['known_at']).isoformat()==known_at]
            assert len(possible)==1;link=possible[0]
            assignments=[r for r in metadata_raw if r['link_id']==link['link_id']and pd.Timestamp(r['assignment_known_at'])<=clock]
            if not assignments:continue
            assignment=max(assignments,key=lambda r:pd.Timestamp(r['assignment_known_at']))
            doc=next(r for r in docs_raw if r['event_id']==event and r['version_id']==version)
            grouped.setdefault(assignment['episode_id'],[]).append((pd.Timestamp(doc['available_at']),event,assignment['event_role']))
        assert set(result.episode_id)==set(grouped)
        for row in result.to_dict('records'):
            history=sorted(grouped[row['episode_id']]);time=max(r[0]for r in history);latest=[r for r in history if r[0]==time]
            assert row['known_history_event_ids']==[r[1]for r in history]
            assert row['latest_source_available_at']==time
            assert row['latest_event_id']==(latest[0][1]if len(latest)==1 else None)
            assert row['latest_event_role']==(latest[0][2]if len(latest)==1 else None)
        records.append(dict(symbol=symbol,as_of=clock.isoformat(),clock_kind=kind,
            episodes=result.to_dict('records'),attributes=result.attrs,actual_historical_episode_admissions=0,
            future_prefix_exact=True,source_clock_reference_exact=True))
    assert calls==123
    original=[r for r in records if r['clock_kind']=='original_decision']
    roles={s:[r['episodes'][0]['latest_event_role']if r['episodes']else None for r in original if r['symbol']==s]for s in targets}
    assert roles['OXY.US']==['FTC_second_request_received',None,'HSR_waiting_period_expired_other_at_closing_conditions_remain',
        'CrownRock_acquisition_completion_recap','CrownRock_acquisition_completion_recap']
    assert roles['ALK.US']==['DOJ_timing_agreement_90day_closing_restriction','DOJ_compliance_certification_90day_period_started',
        'DOJ_compliance_certification_90day_period_started','extended_DOJ_review_period_expired_DOT_approval_pending',
        'extended_DOJ_review_period_expired_DOT_approval_pending']
    assert roles['WM.US']==[None,None,None,None,'Canada_supplementary_information_request_other_clearances_partial']
    for s in ['CVX.US','HES.US']:
        assert roles[s]==[None,None,None,None,'FTC_consent_agreement_arbitration_condition_remains']
    foreign=[r for r in records if r['clock_kind']=='other_issuer_disclosure_only']
    assert len(foreign)==1 and foreign[0]['symbol']=='HES.US'and not foreign[0]['episodes']
    later=[r for r in records if r['clock_kind']=='other_issuer_later_disclosure']
    assert len(later)==1 and later[0]['symbol']=='CVX.US'and len(later[0]['episodes'])==1
    for p,h in frozen.items():assert sha(p)==h,p
    save('native_episode_snapshots.json',records)
    save('episode_results.json',dict(native_episode_entry_calls=calls,underlying_event_reads_delegated_not_double_counted=True,
        company_clock_checks=len(records),future_prefix_comparisons=len(records),scalar_source_clock_comparisons=len(records),
        original_decision_roles=roles,actual_historical_episode_admissions=0,operative_status_certified=False,
        new_FA=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('NATIVE_EPISODES_VERIFIED',calls,len(records),roles,flush=True)


if __name__=='__main__':main()
