"""Real native event reads, prefix checks and actual-vs-modeled annotation clocks."""
from pathlib import Path
from collections import Counter
import hashlib
import json

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_policy_news import issuer_policy_news_at
from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'policy_primary_corpus_native_20261113_v1'


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    protocol=read(HERE/'protocol.json')
    assert sha(PARENT/'evidence_manifest.json')==protocol['source_manifest_sha256']
    parent_files=read(PARENT/'evidence_manifest.json')['files']
    for p,h in parent_files.items():assert sha(p)==h,p
    assert sha(Path('agent/backtest/loaders/issuer_policy_news.py'))==protocol['native_owner_sha256']
    assert sha(PARENT/'review_queue.json')==protocol['queue_sha256']
    documents=pd.DataFrame(read(HERE/'documents.json'))
    scenario=pd.DataFrame(read(HERE/'relations_counterfactual.json'))
    actual=pd.DataFrame(read(HERE/'relations_actual_review.json'))
    reviews=read(HERE/'reviews.json');summary=read(HERE/'annotation_summary.json')
    assert len(documents)==256 and len(reviews)==len(scenario)==len(actual)==21
    assert len({r['episode_id']for r in reviews if r['episode_id']})==8
    bodies={}
    for digest,receipt_path in read(HERE/'source_receipt_paths.json').items():
        receipt=read(receipt_path);body=read_capture_bytes(receipt)
        assert hashlib.sha256(body).hexdigest()==digest
        bodies[digest]=body
    # Evidence spans and original normalized text are independently held in
    # the sealed primary-source corpus; qualifiers never become trading scores.
    for review in reviews:
        assert review['polarity']is None and review['score']is None
        folder=next((PARENT/'runtime/corpus').glob('*__'+review['event_id']))
        proof=read(folder/'admission.json');text=proof['visible_text']
        for field in ['identity_evidence','relation_evidence','qualification_evidence']:
            if review[field]is not None:assert review[field]in text,(review['event_id'],field)
        assert review['content_sha256']==proof['document_sha256']
        assert pd.Timestamp(review['actual_reviewed_at'])>pd.Timestamp(review['model_availability_assumption'])
    closes=xcals.get_calendar('XNYS').schedule.loc['2023-09-01':'2024-01-31','close']
    if closes.dt.tz is None:closes=closes.dt.tz_localize('UTC')
    snapshots=[];calls=0;prefixes=0;historical_actual_admissions=0;after_clock_direct=0;now_direct=0
    for review in reviews:
        symbol=review['symbol'];accession=review['event_id'];available=pd.Timestamp(review['model_availability_assumption'])
        docs=documents[documents.symbol==symbol].copy()
        sc=scenario[scenario.symbol==symbol].copy();ac=actual[actual.symbol==symbol].copy()
        before=closes[closes<available].iloc[-1];after=closes[closes>=available].iloc[0]
        clocks=[('just_before',available-pd.Timedelta(nanoseconds=1)),('exact_available',available),
                ('previous_XNYS_close',before),('next_XNYS_close',after)]
        for label,clock in clocks:
            modeled=issuer_policy_news_at(docs,sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            observed=issuer_policy_news_at(docs,ac,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            assert not observed.association_admitted.any();historical_actual_admissions+=int(observed.association_admitted.sum())
            limited_docs=docs[pd.to_datetime(docs.available_at,utc=True)<=clock]
            limited_sc=sc[(pd.to_datetime(sc.known_at,utc=True)<=clock)&sc.event_id.isin(limited_docs.event_id)]
            prefix=issuer_policy_news_at(limited_docs,limited_sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            pd.testing.assert_frame_equal(modeled,prefix,check_dtype=False);prefixes+=1
            own=modeled[modeled.event_id==accession]
            expected=clock>=available and review['relation']in{'direct_policy_subject','named_affected_product'}
            assert bool(own.association_admitted.any())==expected,(accession,label)
            if label=='exact_available':after_clock_direct+=int(expected)
            snapshots.append(dict(event_id=accession,symbol=symbol,clock_kind=label,as_of=clock.isoformat(),
                                  modeled_own_association=bool(own.association_admitted.any()),
                                  actual_review_own_association=bool(observed[observed.event_id==accession].association_admitted.any()),
                                  prefix_exact=True))
        observed_now=issuer_policy_news_at(docs,ac,bodies,symbol=symbol,as_of=review['actual_reviewed_at'],lookback_days=3650);calls+=1
        own_now=observed_now[observed_now.event_id==accession]
        assert bool(own_now.association_admitted.any())==(review['episode_id']is not None)
        now_direct+=int(own_now.association_admitted.any())
    assert after_clock_direct==now_direct==11 and historical_actual_admissions==0
    for p,h in parent_files.items():assert sha(p)==h,p
    save(HERE/'native_event_snapshots.json',snapshots)
    result=dict(status='native_source_relationship_and_clock_review_complete_not_strategy_evidence',
                source_documents=256,reviewed_hit_documents=21,nonhit_documents_unreviewed=235,
                original_source_unknowns=52,direct_document_relationships=11,unique_direct_episodes=8,
                earlier_NVDA_document_relationships_reused=2,new_source_explicit_document_relationships=9,
                mention_only_documents=10,role_counts=summary['role_counts'],
                actual_native_event_reader_calls=calls,unique_document_clock_checks=len(snapshots),
                future_document_and_relation_prefix_checks=prefixes,historical_actual_review_admissions=0,
                counterfactual_processing_direct_relationships=after_clock_direct,actual_current_review_direct_relationships=now_direct,
                historical_semantic_processing_certified=False,continuous_news_coverage=False,
                semantic_inference_independently_certified=False,complete_original_account_window=False,
                new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,
                new_source_requests=0,new_market_requests=0,polarity_assigned=False,goal_complete=False,
                original_baseline_unchanged=True,orders=0,services_changed=False)
    save(HERE/'results.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
