"""Real native input reads and original-interface compatibility; no account."""
from collections import Counter
from pathlib import Path
import hashlib
import json

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_news import issuer_event_news_at, EVENT_DOMAINS
from backtest.loaders.issuer_policy_news import issuer_policy_news_at
from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def bodies_at(directory):
    bodies={}
    for digest,p in read(directory/'source_receipt_paths.json').items():
        body=read_capture_bytes(read(p));assert hashlib.sha256(body).hexdigest()==digest
        bodies[digest]=body
    return bodies


def history_clocks(available,closes):
    return [('just_before',available-pd.Timedelta(nanoseconds=1)),('exact_available',available),
            ('previous_XNYS_close',closes[closes<available].iloc[-1]),('next_XNYS_close',closes[closes>=available].iloc[0])]


def assert_dependencies():
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    parent=ROOT/'agent/research/policy_full_corpus_native_20261113_v1'
    for p,h in read(parent/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p


def main():
    assert not(HERE/'evidence_manifest.json').exists();assert_dependencies()
    protocol=read(HERE/'protocol.json')
    assert sha(ROOT/'agent/backtest/loaders/issuer_event_news.py')==protocol['native_event_owner_sha256']
    assert sha(ROOT/'agent/backtest/loaders/issuer_policy_news.py')==protocol['native_owner_sha256']
    documents=pd.DataFrame(read(HERE/'documents.json'));scenario=pd.DataFrame(read(HERE/'relations_counterfactual.json'))
    actual=pd.DataFrame(read(HERE/'relations_actual_review.json'));reviews=read(HERE/'reviews.json');bodies=bodies_at(HERE)
    assert len(documents)==314 and len(reviews)==len(actual)==len(scenario)==22
    closes=xcals.get_calendar('XNYS').schedule.loc['2021-12-01':'2022-04-30','close']
    if closes.dt.tz is None:closes=closes.dt.tz_localize('UTC')
    snapshots=[];event_calls=0;prefixes=0;historical_admitted=0;counterfactual=0;current=0;domains=Counter()
    for review in reviews:
        available=pd.Timestamp(review['model_availability_assumption']);assert pd.Timestamp(review['actual_reviewed_at'])>available
        proof=read(Path(review['source_directory'])/'admission.json');text=proof['visible_text']
        assert proof['document_sha256']==review['content_sha256'] and review['polarity']is None and review['score']is None
        for field in ['identity_evidence','relation_evidence','qualification_evidence']:
            if review[field] is not None:assert review[field]in text
        symbol=review['symbol'];event=review['event_id'];docs=documents[documents.symbol==symbol].copy()
        sc=scenario[scenario.symbol==symbol].copy();ac=actual[actual.symbol==symbol].copy()
        expected=review['relation']in EVENT_DOMAINS
        for label,clock in history_clocks(available,closes):
            modeled=issuer_event_news_at(docs,sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);event_calls+=1
            observed=issuer_event_news_at(docs,ac,bodies,symbol=symbol,as_of=clock,lookback_days=90);event_calls+=1
            assert not observed.event_association_admitted.any();historical_admitted+=int(observed.event_association_admitted.sum())
            limited_docs=docs[pd.to_datetime(docs.available_at,utc=True)<=clock]
            limited_sc=sc[(pd.to_datetime(sc.known_at,utc=True)<=clock)&sc.event_id.isin(limited_docs.event_id)]
            prefix=issuer_event_news_at(limited_docs,limited_sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);event_calls+=1
            pd.testing.assert_frame_equal(modeled,prefix,check_dtype=False);prefixes+=1
            own=modeled[modeled.event_id==event];admitted=bool(own.event_association_admitted.any())
            assert admitted==(expected and clock>=available),(event,label)
            if label=='exact_available':
                counterfactual+=int(admitted)
                if admitted:domains[own.event_domain.iloc[0]]+=1
            snapshots.append(dict(event_id=event,clock_kind=label,as_of=clock.isoformat(),counterfactual_own_event_admitted=admitted,
                                  historical_actual_own_event_admitted=False,prefix_exact=True))
        now=issuer_event_news_at(docs,ac,bodies,symbol=symbol,as_of=review['actual_reviewed_at'],lookback_days=3650);event_calls+=1
        admitted=bool(now[now.event_id==event].event_association_admitted.any());assert admitted==expected
        current+=int(admitted)
    assert current==counterfactual==15 and historical_admitted==0 and prefixes==88 and event_calls==286
    # Previously sealed policy-only inputs retain all selected versions, links,
    # source excerpts and admission decisions under the additive adapter.
    prior=HERE.parent/'policy_semantic_review_native_20261113_v1';old_manifest=read(prior/'evidence_manifest.json')
    for p,h in old_manifest['files'].items():assert sha(p)==h,p
    old_docs=pd.DataFrame(read(prior/'documents.json'));old_links=pd.DataFrame(read(prior/'relations_counterfactual.json'))
    old_bodies=bodies_at(prior);old_closes=xcals.get_calendar('XNYS').schedule.loc['2023-09-01':'2024-01-31','close']
    if old_closes.dt.tz is None:old_closes=old_closes.dt.tz_localize('UTC')
    compatibility=[];policy_calls=0
    for review in read(prior/'reviews.json'):
        symbol=review['symbol'];docs=old_docs[old_docs.symbol==symbol];links=old_links[old_links.symbol==symbol]
        for label,clock in history_clocks(pd.Timestamp(review['model_availability_assumption']),old_closes):
            old=issuer_policy_news_at(docs,links,old_bodies,symbol=symbol,as_of=clock,lookback_days=90);policy_calls+=1
            new=issuer_event_news_at(docs,links,old_bodies,symbol=symbol,as_of=clock,lookback_days=90);event_calls+=1
            assert old.association_admitted.tolist()==new.event_association_admitted.tolist()
            pd.testing.assert_frame_equal(old.drop(columns=['association_admitted','reason']),new.drop(columns=['event_association_admitted','event_domain','reason']),check_dtype=False)
            compatibility.append(dict(event_id=review['event_id'],clock_kind=label,as_of=clock.isoformat(),source_versions_links_and_admission_exact=True))
    for p,h in old_manifest['files'].items():assert sha(p)==h,p
    assert_dependencies()
    save('native_event_snapshots.json',snapshots);save('legacy_compatibility.json',compatibility)
    result=dict(status='typed_native_source_review_complete_not_strategy_evidence',source_issuer_records=335,source_ready_records=314,
         source_unknown_records=21,reviewed_literal_hit_sources=22,unreviewed_nonhit_source_records=292,
         typed_direct_source_relationships=current,domain_counts=dict(domains),mention_only_sources=7,
         actual_native_event_reader_calls=event_calls,original_policy_comparator_calls=policy_calls,
         total_native_input_function_calls=event_calls+policy_calls,unique_new_document_clock_checks=len(snapshots),
         preserved_preflight_event_reader_calls=370,preserved_preflight_policy_comparator_calls=84,
         cumulative_native_input_function_calls=event_calls+policy_calls+454,
         new_future_document_and_relation_prefix_checks=prefixes,legacy_policy_clock_compatibility_checks=len(compatibility),
         actual_historical_annotation_admissions=0,counterfactual_processing_event_admissions=counterfactual,
         original_policy_interface_unchanged=True,collector_frozen_owners_unchanged=True,
         no_automatic_classifier=True,no_scores_or_polarity=True,corporate_forecast_is_not_policy_actual=True,
         historical_firstseen_certified=False,semantic_inference_independently_certified=False,continuous_news_coverage=False,
         independent_oos=False,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,
         new_source_requests=0,new_market_requests=0,new_dedicated_dividend_action_requests=0,orders=0,services_changed=False,goal_complete=False)
    save('results.json',result);print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
