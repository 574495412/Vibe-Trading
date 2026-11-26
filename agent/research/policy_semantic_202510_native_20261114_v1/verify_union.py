"""Native merged-ledger reads versus independent source/annotation clock rows."""
from pathlib import Path
from collections import Counter
import hashlib
import json

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_news import issuer_event_news_at, EVENT_DOMAINS
from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def reference_rows(documents,relations,symbol,clock):
    """Supporting scalar selection,not a funded return or primary event reader."""
    selected={}
    for doc in documents:
        at=pd.Timestamp(doc['available_at'])
        if doc['symbol']!=symbol or at>clock:continue
        old=selected.get(doc['event_id'])
        if old is None or at>pd.Timestamp(old['available_at']):selected[doc['event_id']]=doc
    result={}
    for event,doc in selected.items():
        if pd.Timestamp(doc['available_at'])<clock-pd.Timedelta(days=90):continue
        eligible=[r for r in relations if r['event_id']==event and r['version_id']==doc['version_id']and pd.Timestamp(r['known_at'])<=clock]
        eligible.sort(key=lambda r:pd.Timestamp(r['known_at']))
        known=eligible[-1]if eligible else None
        result[event]=(doc['version_id'],known['relation']if known else None,
                       pd.Timestamp(known['known_at']).isoformat()if known else None)
    return result


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    protocol=read(HERE/'union_protocol.json')
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    for p,h in read(HERE/'union_implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    original_docs=read(HERE/'union_documents.json');original_sc=read(HERE/'union_relations_counterfactual.json')
    docs=pd.DataFrame(original_docs);sc=pd.DataFrame(original_sc);ac=pd.DataFrame(read(HERE/'union_relations_actual_review.json'))
    reviews=read(HERE/'union_review_index.json');summary=read(HERE/'union_summary.json');bodies={}
    for digest,path in read(HERE/'union_source_receipt_paths.json').items():
        body=read_capture_bytes(read(path));assert hashlib.sha256(body).hexdigest()==digest;bodies[digest]=body
    assert len(docs)==4084 and len(sc)==len(ac)==len(reviews)==305
    symbols=sorted({r['symbol']for r in reviews.values()});assert len(symbols)==read(HERE/'union_protocol.json')['reviewed_symbols']
    snapshots=[];totals=[];calls=0;cal=xcals.get_calendar('XNYS')
    for day in protocol['native_query_original_decisions']:
        clock=cal.session_close(pd.Timestamp(day));known=[];unreviewed=0
        for symbol in symbols:
            d=docs[docs.symbol==symbol];s=sc[sc.symbol==symbol];a=ac[ac.symbol==symbol]
            model=issuer_event_news_at(d,s,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            actual=issuer_event_news_at(d,a,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            assert not actual.event_association_admitted.any()
            limited=d[pd.to_datetime(d.available_at,utc=True)<=clock]
            links=s[(pd.to_datetime(s.known_at,utc=True)<=clock)&s.event_id.isin(limited.event_id)]
            prefix=issuer_event_news_at(limited,links,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            pd.testing.assert_frame_equal(model,prefix,check_dtype=False)
            reference=reference_rows(original_docs,original_sc,symbol,clock)
            observed={r.event_id:(r.version_id,r.relation if pd.notna(r.relation)else None,
                       pd.Timestamp(r.relation_available_at).isoformat()if pd.notna(r.relation_available_at)else None)
                       for r in model.itertuples()}
            assert observed==reference,(day,symbol)
            expected={event for event,(_,relation,_)in reference.items()if relation in EVENT_DOMAINS}
            own=model[model.event_association_admitted];assert set(own.event_id)==expected
            known.extend(own.event_id.tolist());unknown=int(model.reason.eq('unreviewed_current_version').sum());unreviewed+=unknown
            snapshots.append(dict(decision=day,as_of=clock.isoformat(),symbol=symbol,
                known_counterfactual_event_ids=own.event_id.tolist(),actual_historical_admissions=0,
                unreviewed_source_rows=unknown,source_annotation_clock_reference_exact=True,future_prefix_exact=True,
                coverage_complete=False,no_news_absence_inferred=False))
        groups={reviews[event]['episode_id']for event in known}
        totals.append(dict(decision=day,as_of=clock.isoformat(),known_document_relationships=len(known),
                           issuer_story_groups=len(groups),unreviewed_source_rows=unreviewed,
                           actual_historical_admissions=0,complete_original_account_news=False))
        print('UNION_NATIVE_DECISION',day,len(known),len(groups),'unreviewed',unreviewed,flush=True)
    assert [r['known_document_relationships']for r in totals]==[r['known_document_relationships']for r in read(HERE/'union_expected_source_counts.json')['decisions']]
    assert [r['issuer_story_groups']for r in totals]==[r['issuer_story_groups']for r in read(HERE/'union_expected_source_counts.json')['decisions']]
    assert calls==3*len(symbols)*len(protocol['native_query_original_decisions']) and len(snapshots)==len(symbols)*len(protocol['native_query_original_decisions'])
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    save('union_native_decision_inputs.json',snapshots)
    save('union_native_results.json',dict(status='partial_source_union_native_input_verified_not_strategy_evidence',
         document_symbol_rows=len(docs),source_bytes_hashes_verified=len(bodies),reviewed_documents=len(reviews),
         relation_counts=summary['relation_counts'],original_source_unknown_records=307,
         unreviewed_source_rows=len(docs)-len(reviews),reviewed_symbols=len(symbols),actual_native_reader_calls=calls,
         stock_decision_checks=len(snapshots),future_prefix_comparisons=len(snapshots),scalar_source_clock_comparisons=len(snapshots),
         decisions=totals,canonical_identity_verified=True,source_inputs_preserved=True,
         actual_historical_annotation_admissions=0,complete_original_account_news=False,continuous_news_coverage=False,
         historical_firstseen_certified=False,semantic_classifier_certified=False,new_FA=0,new_accounts=0,new_benches=0,
         calendar_cagr=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
    print('UNION_NATIVE_VERIFIED',calls,len(snapshots),flush=True)


if __name__=='__main__':main()
