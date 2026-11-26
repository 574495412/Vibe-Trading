"""Actual native reads on a new frozen source quarter, not an account engine."""
from pathlib import Path
from collections import Counter
import hashlib
import json

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_news import issuer_event_news_at, EVENT_DOMAINS
from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def dependencies():
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    for p,h in read(HERE/'preparation_manifest.json')['files'].items():assert sha(p)==h,p
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    prior=HERE.parent/'policy_semantic_2022q1_native_20261113_v1'
    manifest=read(prior/'evidence_manifest.json')
    for p,h in manifest['files'].items():assert sha(p)==h,p
    for p,h in manifest['native_owner_hashes'].items():assert sha(p)==h,p


def main():
    assert not(HERE/'evidence_manifest.json').exists();dependencies()
    protocol=read(HERE/'protocol.json');docs=pd.DataFrame(read(HERE/'documents.json'))
    scenario=pd.DataFrame(read(HERE/'relations_counterfactual.json'));actual=pd.DataFrame(read(HERE/'relations_actual_review.json'))
    reviews=read(HERE/'reviews.json');summary=read(HERE/'annotation_summary.json');queue={q['accession']:q for q in read(HERE/'review_queue.json')}
    assert len(docs)==243 and len(reviews)==len(scenario)==len(actual)==27
    assert protocol['source_event_records']==269 and protocol['source_unknown_records']==len(read(HERE/'unknown_sources.json'))==26
    bodies={}
    for digest,path in read(HERE/'source_receipt_paths.json').items():
        body=read_capture_bytes(read(path));assert hashlib.sha256(body).hexdigest()==digest;bodies[digest]=body
    closes=xcals.get_calendar('XNYS').schedule.loc['2023-06-01':'2023-10-31','close']
    if closes.dt.tz is None:closes=closes.dt.tz_localize('UTC')
    calls=0;prefixes=0;historical=0;counterfactual=0;current=0;domains=Counter();snapshots=[]
    for review in reviews:
        q=queue[review['accession']];proof=read(Path(q['directory'])/'admission.json');text=proof['visible_text']
        assert review['issuer_id']=='cik:'+q['cik']=='cik:'+proof['cik']
        assert review['symbol']==q['symbols'][0] and proof['document_sha256']==review['content_sha256']
        assert review['event_id']==q['cik']+'__'+q['accession']+'__'+review['symbol']
        assert review['polarity']is None and review['score']is None
        for f in ['identity_evidence','relation_evidence','qualification_evidence']:
            if review[f]is not None:assert review[f]in text
        available=pd.Timestamp(review['model_availability_assumption']);assert pd.Timestamp(review['actual_reviewed_at'])>available
        symbol=review['symbol'];event=review['event_id'];d=docs[docs.symbol==symbol].copy()
        sc=scenario[scenario.symbol==symbol].copy();ac=actual[actual.symbol==symbol].copy()
        clocks=[('just_before',available-pd.Timedelta(nanoseconds=1)),('exact_available',available),
                ('previous_XNYS_close',closes[closes<available].iloc[-1]),('next_XNYS_close',closes[closes>=available].iloc[0])]
        expected=review['relation']in EVENT_DOMAINS
        for label,clock in clocks:
            modeled=issuer_event_news_at(d,sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            observed=issuer_event_news_at(d,ac,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            assert not observed.event_association_admitted.any();historical+=int(observed.event_association_admitted.sum())
            limited=d[pd.to_datetime(d.available_at,utc=True)<=clock]
            ls=sc[(pd.to_datetime(sc.known_at,utc=True)<=clock)&sc.event_id.isin(limited.event_id)]
            prefix=issuer_event_news_at(limited,ls,bodies,symbol=symbol,as_of=clock,lookback_days=90);calls+=1
            pd.testing.assert_frame_equal(modeled,prefix,check_dtype=False);prefixes+=1
            own=modeled[modeled.event_id==event];admitted=bool(own.event_association_admitted.any())
            assert admitted==(expected and clock>=available),(event,label)
            if label=='exact_available':
                counterfactual+=int(admitted)
                if admitted:domains[own.event_domain.iloc[0]]+=1
            snapshots.append(dict(event_id=event,symbol=symbol,clock_kind=label,as_of=clock.isoformat(),
                                  counterfactual_own_admitted=admitted,historical_actual_own_admitted=False,prefix_exact=True))
        now=issuer_event_news_at(d,ac,bodies,symbol=symbol,as_of=review['actual_reviewed_at'],lookback_days=3650);calls+=1
        own_now=bool(now[now.event_id==event].event_association_admitted.any());assert own_now==expected;current+=int(own_now)
    assert calls==351 and prefixes==len(snapshots)==108 and historical==0 and counterfactual==current==15
    assert summary['relation_counts']=={'direct_policy_subject':7,'direct_business_subject':8,'mention_only':11,'unknown':1}
    calendar=read(HERE/'original_decision_calendar.json')
    assert sha(calendar['source_path'])==calendar['source_sha256']
    venue=xcals.get_calendar('XNYS');decision_rows=[];monthly_calls=0
    for day,execution in zip(calendar['decisions'],calendar['executions'],strict=True):
        clock=venue.session_close(pd.Timestamp(day));assert str(venue.next_session(pd.Timestamp(day)).date())==execution
        totals=Counter()
        for symbol in sorted({r['symbol']for r in reviews}):
            d=docs[docs.symbol==symbol];sc=scenario[scenario.symbol==symbol];ac=actual[actual.symbol==symbol]
            modeled=issuer_event_news_at(d,sc,bodies,symbol=symbol,as_of=clock,lookback_days=90);monthly_calls+=1
            observed=issuer_event_news_at(d,ac,bodies,symbol=symbol,as_of=clock,lookback_days=90);monthly_calls+=1
            limited=d[pd.to_datetime(d.available_at,utc=True)<=clock]
            links=sc[(pd.to_datetime(sc.known_at,utc=True)<=clock)&sc.event_id.isin(limited.event_id)]
            prefix=issuer_event_news_at(limited,links,bodies,symbol=symbol,as_of=clock,lookback_days=90);monthly_calls+=1
            pd.testing.assert_frame_equal(modeled,prefix,check_dtype=False)
            assert not observed.event_association_admitted.any()
            admitted=modeled[modeled.event_association_admitted]
            unresolved=int(modeled.reason.eq('unreviewed_current_version').sum())
            totals['known_relationships']+=len(admitted);totals['unreviewed_source_rows']+=unresolved
            decision_rows.append(dict(decision=day,execution=execution,as_of=clock.isoformat(),symbol=symbol,
                known_counterfactual_event_ids=admitted.event_id.tolist(),actual_historical_admissions=0,
                unreviewed_available_source_rows=unresolved,prefix_exact=True,coverage_complete=False,
                no_news_absence_inferred=False,scope='Only this frozen Jul-Sep source collection and27manual reviews'))
        print('ORIGINAL_DECISION',day,dict(totals),flush=True)
    assert monthly_calls==189 and len(decision_rows)==63
    assert [sum(len(r['known_counterfactual_event_ids'])for r in decision_rows if r['decision']==day)for day in calendar['decisions']]==[3,6,15]
    save('original_first_two_decision_inputs.json',decision_rows)
    dependencies()
    save('native_event_snapshots.json',snapshots)
    save('results.json',dict(status='Q3_native_input_review_complete_not_economic_evidence',source_event_records=269,
         source_ready_records=243,source_unknown_records=26,reviewed_literal_hit_sources=27,unreviewed_nonhit_source_records=216,
         typed_direct_relationships=15,domain_counts=dict(domains),mention_only_sources=11,relationship_unknown_sources=1,
         actual_native_event_reader_calls=calls+monthly_calls,event_availability_calls=calls,original_decision_input_calls=monthly_calls,original_stock_decision_checks=len(decision_rows),document_clock_checks=len(snapshots),future_prefix_checks=prefixes,
         actual_historical_review_admissions=historical,counterfactual_processing_admissions=counterfactual,
         original_collector_owners_unchanged=True,native_event_reader_unchanged_from_prior_validated_study=True,
         independent_semantic_classifier_certified=False,historical_firstseen_certified=False,continuous_news_coverage=False,
         new_episode_tests_and_existing_interface_tests_logged_separately=True,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
         calendar_cagr=None,max_drawdown=None,new_source_requests=0,new_market_requests=0,new_dividend_action_requests=0,
         orders=0,services_changed=False,goal_complete=False))
    print(read(HERE/'results.json'),flush=True)


if __name__=='__main__':main()
