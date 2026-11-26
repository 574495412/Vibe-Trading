"""Invoke owning native event/episode readers; never simulate funded returns."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
from urllib.parse import urlsplit

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_news import EVENT_DOMAINS, issuer_event_news_at
from backtest.loaders.issuer_event_episodes import latest_issuer_episode_disclosures_at
from backtest.loaders.source_archive import read_capture_bytes

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'policy_full_corpus_native_20261113_v1'


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, x):
    (HERE/name).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False,
        default=lambda v: v.isoformat() if isinstance(v, pd.Timestamp) else str(v))+'\n')


def check_inputs():
    for name, key in [('preparation_manifest.json', 'files'), ('implementation_freeze.json', 'owner_hashes')]:
        for p, h in read(HERE/name)[key].items(): assert sha(p) == h, p
    for p, h in read(HERE/'input_dependencies.json').items(): assert sha(p) == h, p
    for p, h in read(PARENT/'implementation_freeze.json')['owner_hashes'].items(): assert sha(p) == h, p
    tests = read(HERE/'test_receipt_reused.json')
    assert tests['passed'] == 45 and sha(tests['original_log_path']) == tests['log_sha256']
    for p, h in tests['native_source_hashes'].items(): assert sha(p) == h, p


def main():
    assert not (HERE/'results.json').exists()
    check_inputs()
    raw = read(HERE/'documents.json'); docs = pd.DataFrame(raw)
    reviews = read(HERE/'reviews.json'); events = read(HERE/'events.json')
    scenario = pd.DataFrame(read(HERE/'relations_counterfactual.json'))
    actual = pd.DataFrame(read(HERE/'relations_actual_review.json'))
    lookup = {(e['cik'], e['accession'], e['symbols'][0]): e for e in events}
    bodies = {}
    for digest, path in read(HERE/'source_receipt_paths.json').items():
        body = read_capture_bytes(read(path)); assert hashlib.sha256(body).hexdigest() == digest
        bodies[digest] = body
    # Independent source-URL accession identity, not a regex over event_id.
    for row in raw:
        parts = urlsplit(row['source_url']).path.split('/')
        cik, compact = parts[4].zfill(10), parts[5]
        assert re.fullmatch(r'\d{18}', compact)
        accession = compact[:10]+'-'+compact[10:12]+'-'+compact[12:]
        event = lookup[(cik, accession, row['symbol'])]
        assert row == dict(event_id=cik+'__'+accession+'__'+row['symbol'], accession=accession,
            version_id=row['content_sha256'][:16], symbol=event['symbols'][0], issuer_id='cik:'+cik,
            published_at=event['published_at'], available_at=event['modeled_available_at'],
            source_url=event['source_url'], content_sha256=row['content_sha256'])
        source = PARENT/'runtime/corpus'/(cik+'__'+accession)
        admission = read(source/'admission.json')
        assert admission['document_sha256'] == row['content_sha256']
        assert admission['cik'] == cik
    assert len(raw) == 334 and len(reviews) == 18
    venue = xcals.get_calendar('XNYS')
    closes = venue.schedule.loc['2023-12-01':'2024-04-30', 'close']
    if closes.dt.tz is None: closes = closes.dt.tz_localize('UTC')
    calls, current, counterfactual, prefixes = 0, 0, 0, 0
    snapshots = []
    for review in reviews:
        text = read(Path(review['source_directory'])/'admission.json')['visible_text']
        for field in ['identity_evidence', 'relation_evidence', 'qualification_evidence']:
            if review[field] is not None: assert review[field] in text
        assert review['polarity'] is review['score'] is None
        available = pd.Timestamp(review['model_availability_assumption'])
        assert pd.Timestamp(review['actual_reviewed_at']) > available
        symbol, event = review['symbol'], review['event_id']
        d, s, a = docs[docs.symbol==symbol], scenario[scenario.symbol==symbol], actual[actual.symbol==symbol]
        expected = review['relation'] in EVENT_DOMAINS
        clocks = [('before_available', available-pd.Timedelta(nanoseconds=1)), ('exact_available', available),
            ('previous_XNYS_close', closes[closes<available].iloc[-1]),
            ('next_XNYS_close', closes[closes>=available].iloc[0])]
        for kind, clock in clocks:
            result = issuer_event_news_at(d, s, bodies, symbol=symbol, as_of=clock, lookback_days=90); calls += 1
            observed = issuer_event_news_at(d, a, bodies, symbol=symbol, as_of=clock, lookback_days=90); calls += 1
            assert not observed.event_association_admitted.any()
            limited = d[pd.to_datetime(d.available_at, utc=True)<=clock]
            ls = s[(pd.to_datetime(s.known_at, utc=True)<=clock)&s.event_id.isin(limited.event_id)]
            prefix = issuer_event_news_at(limited, ls, bodies, symbol=symbol, as_of=clock, lookback_days=90); calls += 1
            pd.testing.assert_frame_equal(result, prefix, check_dtype=False); prefixes += 1
            own = bool(result[result.event_id==event].event_association_admitted.any())
            assert own == (expected and clock>=available), (event, kind)
            if kind == 'exact_available': counterfactual += int(own)
            snapshots.append(dict(event_id=event, symbol=symbol, as_of=clock.isoformat(),
                clock_kind=kind, own_counterfactual_admitted=own, actual_historical_admitted=False, future_prefix_exact=True))
        now = issuer_event_news_at(d, a, bodies, symbol=symbol, as_of=review['actual_reviewed_at'], lookback_days=3650); calls += 1
        own = bool(now[now.event_id==event].event_association_admitted.any())
        assert own == expected; current += int(own)
    assert calls == 234 and prefixes == 72 and counterfactual == current == 11
    calendar = read(HERE/'original_decision_calendar.json')
    assert sha(calendar['source_path']) == calendar['source_sha256']
    original = read(calendar['source_path'])['markets']['US']['calendars']['monthly']
    for decision, execution in zip(calendar['decisions'], calendar['executions'], strict=True):
        assert (decision, execution) in list(zip(original['decisions'], original['executions'], strict=True))
    monthly, decision_inputs, expected_counts = 0, [], [2,6,11]
    symbols = sorted({r['symbol'] for r in reviews}); assert len(symbols) == 16
    for day, execution, expected in zip(calendar['decisions'], calendar['executions'], expected_counts, strict=True):
        clock = venue.session_close(pd.Timestamp(day))
        assert str(venue.next_session(pd.Timestamp(day)).date()) == execution
        total = Counter()
        for symbol in symbols:
            d, s, a = docs[docs.symbol==symbol], scenario[scenario.symbol==symbol], actual[actual.symbol==symbol]
            result = issuer_event_news_at(d, s, bodies, symbol=symbol, as_of=clock, lookback_days=90); monthly += 1
            observed = issuer_event_news_at(d, a, bodies, symbol=symbol, as_of=clock, lookback_days=90); monthly += 1
            assert not observed.event_association_admitted.any()
            limited = d[pd.to_datetime(d.available_at, utc=True)<=clock]
            ls = s[(pd.to_datetime(s.known_at, utc=True)<=clock)&s.event_id.isin(limited.event_id)]
            prefix = issuer_event_news_at(limited, ls, bodies, symbol=symbol, as_of=clock, lookback_days=90); monthly += 1
            pd.testing.assert_frame_equal(result, prefix, check_dtype=False)
            known = result[result.event_association_admitted]
            missing = int(result.reason.eq('unreviewed_current_version').sum())
            total['known_relationships'] += len(known); total['unreviewed_available_source_rows'] += missing
            decision_inputs.append(dict(decision=day, execution=execution, symbol=symbol, as_of=clock.isoformat(),
                known_counterfactual_event_ids=known.event_id.tolist(), unreviewed_available_source_rows=missing,
                actual_historical_admissions=0, future_prefix_exact=True, coverage_complete=False))
        assert total['known_relationships'] == expected, (day, total)
        print('DECISION', day, dict(total), flush=True)
    assert monthly == 144 and len(decision_inputs) == 48
    # Same-story update check: explicitly declared role metadata has its own clock.
    ma = pd.DataFrame(read(HERE/'episode_assignments_actual_review.json'))
    ms = pd.DataFrame(read(HERE/'episode_assignments_counterfactual.json'))
    symbol = 'ALK.US'; d = docs[docs.symbol==symbol]; s = scenario[scenario.symbol==symbol]; a = actual[actual.symbol==symbol]
    ms, ma = ms[ms.symbol==symbol], ma[ma.symbol==symbol]
    clocks = []
    for r in reviews:
        if r['symbol'] == symbol:
            clock = pd.Timestamp(r['model_availability_assumption'])
            clocks.extend([(clock-pd.Timedelta(nanoseconds=1),'before_disclosure'), (clock,'exact_disclosure')])
    clocks.extend((venue.session_close(pd.Timestamp(day)), 'original_decision') for day in calendar['decisions'])
    episodes, episode_calls = [], 0
    for clock, kind in clocks:
        result = latest_issuer_episode_disclosures_at(d,s,bodies,ms,symbol=symbol,as_of=clock); episode_calls += 1
        observed = latest_issuer_episode_disclosures_at(d,a,bodies,ma,symbol=symbol,as_of=clock); episode_calls += 1
        assert observed.empty and not result.attrs['coverage_complete'] and not result.attrs['operative_status_certified']
        limited = d[pd.to_datetime(d.available_at,utc=True)<=clock]
        ls = s[(pd.to_datetime(s.known_at,utc=True)<=clock)&s.event_id.isin(limited.event_id)]
        lm = ms[(pd.to_datetime(ms.assignment_known_at,utc=True)<=clock)&ms.link_id.isin(ls.link_id)]
        prefix = latest_issuer_episode_disclosures_at(limited,ls,bodies,lm,symbol=symbol,as_of=clock); episode_calls += 1
        pd.testing.assert_frame_equal(result,prefix,check_dtype=False)
        # Independent latest source-clock reference; review clock never selects the winner.
        known = [r for r in reviews if r['symbol']==symbol and pd.Timestamp(r['model_availability_assumption'])<=clock
                 and pd.Timestamp(r['model_availability_assumption'])>=clock-pd.Timedelta(days=90)]
        assert len(result) == int(bool(known))
        if known:
            latest = max(known,key=lambda r:pd.Timestamp(r['model_availability_assumption']))
            assert result.latest_event_id.iloc[0] == latest['event_id']
            assert result.latest_event_role.iloc[0] == latest['event_role']
        episodes.append(dict(as_of=clock.isoformat(),clock_kind=kind,episodes=result.to_dict('records'),
            attributes=result.attrs,future_prefix_exact=True,source_clock_reference_exact=True,actual_historical_admissions=0))
    assert episode_calls == 21 and len(episodes) == 7
    roles = [r['episodes'][0]['latest_event_role'] if r['episodes'] else None for r in episodes if r['clock_kind']=='original_decision']
    assert roles == [None,'DOJ_second_request_received','DOJ_timing_agreement_90day_closing_restriction']
    save('native_event_snapshots.json',snapshots); save('original_decision_inputs.json',decision_inputs)
    save('native_episode_snapshots.json',episodes)
    check_inputs()
    save('results.json',dict(status='Native source input review complete;not economic evidence',
        source_event_records=362,source_ready_records=334,source_unknown_records=28,
        reviewed_documents=18,typed_direct_relationships=11,policy_relationships=8,business_relationships=3,
        mention_only_documents=6,relationship_unknown_documents=1,unreviewed_nonhit_sources=316,
        document_lineage_rows_checked=334,new_native_event_entry_calls=calls+monthly,
        event_boundary_calls=calls,document_clock_checks=72,document_prefix_comparisons=72,
        original_decision_input_calls=monthly,original_stock_decision_checks=48,
        original_decision_known_document_counts=expected_counts,new_native_episode_entry_calls=episode_calls,
        episode_company_clock_checks=7,ALK_original_decision_roles=roles,
        total_new_native_public_entry_calls=calls+monthly+episode_calls,actual_historical_admissions=0,
        existing_45_tests_reused_not_new=True,independent_semantic_classifier_certified=False,
        historical_firstseen_certified=False,continuous_news_coverage=False,operative_status_certified=False,
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,
        new_market_requests=0,new_dividend_action_requests=0,orders=0,services_changed=False,goal_complete=False))
    print('NATIVE_Q1_INPUTS_VERIFIED',calls+monthly+episode_calls,roles,flush=True)


if __name__ == '__main__': main()
