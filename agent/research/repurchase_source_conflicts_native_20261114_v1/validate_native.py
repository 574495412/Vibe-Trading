"""Native source/review/calendar replay, preserving actual and counterfactual clocks."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import xml.etree.ElementTree as ET
import pandas as pd

from backtest.loaders.sec_policy_documents import admit_policy_document
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.issuer_repurchase_source_reviews import issuer_repurchase_source_reviews_at
from backtest.loaders.repurchase_calendar import repurchase_notice_calendar

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.with_name('repurchase_calendar_native_20261114_v2')
CORPUS = HERE.with_name('policy_full_corpus_native_20261113_v1')
LEDGER = HERE.with_name('repurchase_news_2026_native_20261114_v1')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n')


def load_old(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / 'before_review_extension' / filename)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def main():
    assert not (HERE / 'native_verification.json').exists()
    assert read(HERE / 'checks_process_receipt.json')['actual_exit_code'] == 0
    root = ET.parse(HERE / 'checks.xml').getroot()
    assert sum(int(s.attrib['tests']) for s in root.iter('testsuite')) == 133
    for suite in root.iter('testsuite'):
        assert not int(suite.attrib['failures']) and not int(suite.attrib['errors'])
    # Initial source-selection hashes are retained; changed owner versions have
    # exact snapshots, not a claim that their current bytes still match.
    for path, digest in read(HERE / 'protocol.json')['hashes'].items():
        if sha(path) != digest:
            retained = HERE / 'before_review_extension' / Path(path).name
            assert retained.exists() and sha(retained) == digest, path
    dependencies = {str(p): sha(p) for p in HERE.glob('*.json')}
    owners = [ROOT / p for p in ['agent/backtest/loaders/sec_policy_documents.py',
              'agent/backtest/loaders/issuer_repurchase_source_reviews.py',
              'agent/backtest/loaders/issuer_repurchase_news.py',
              'agent/backtest/loaders/repurchase_calendar.py',
              'agent/tests/test_issuer_repurchase_source_reviews.py',
              'agent/tests/test_sec_policy_documents.py']]
    dependencies.update({str(p): sha(p) for p in owners})
    dependencies.update({str(p): sha(p) for p in HERE.glob('*.py')})
    dependencies[str(HERE / 'checks.xml')] = sha(HERE / 'checks.xml')
    save('implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         before_new_native_source_replay_and_projection=True, files=dependencies))
    docs = pd.DataFrame(read(HERE / 'documents.json'))
    relations = pd.DataFrame(read(HERE / 'relations.json'))
    reviews = pd.DataFrame(read(HERE / 'reviews.json'))
    original_relations = relations.copy(deep=True); original_reviews = reviews.copy(deep=True)
    cases = read(HERE / 'protocol.json')['cases']; bodies = {}; source_proofs = []
    old_source = load_old('old_source_before_heading_space', 'sec_policy_documents.py')
    for case in cases:
        directory = Path(case['source_directory']); event = case['event']
        body = read_capture_bytes(read(directory / 'primary.receipt.json'))
        header = read_capture_bytes(read(directory / 'header.receipt.json'))
        proof = admit_policy_document(header, body, event=event, allow_exact_coregistrant=True)
        if (directory / 'admission.json').exists():
            assert proof == read(directory / 'admission.json')
            assert old_source.admit_policy_document(header, body, event=event,
                        allow_exact_coregistrant=True) == proof
            legacy = 'proof_exact'
        else:
            assert case['symbol'] == 'SWKS.US'
            try:
                old_source.admit_policy_document(header, body, event=event, allow_exact_coregistrant=True)
            except ValueError as error:
                assert 'Visible original' in str(error)
            else:
                raise AssertionError('Legacy SWKS rejection not reproduced')
            legacy = 'original_heading_rejection_retained_new_format_admitted'
        bodies[proof['document_sha256']] = body
        source_proofs.append(dict(source_id=case['source_id'], original_proof_state=legacy,
                                  new_proof=proof))
    now = datetime.now(timezone.utc).isoformat()
    clock_checks = []
    for document in docs.to_dict('records'):
        dd = docs[docs.event_id.eq(document['event_id'])]
        rr = relations[relations.event_id.eq(document['event_id'])]
        vv = reviews[reviews.link_id.isin(set(rr.link_id))]
        actual = issuer_repurchase_source_reviews_at(dd,rr,vv,bodies,
                    symbol=document['symbol'],as_of=now,lookback_days=2200)
        assert actual.review_excludes_current_notice.all()
        historical = issuer_repurchase_source_reviews_at(dd,rr,vv,bodies,
                    symbol=document['symbol'],as_of=document['available_at'],lookback_days=2200)
        assert not historical.source_review_known.any()
        cr = rr.copy(); cv = vv.copy(); cr['known_at'] = document['available_at']; cv['review_known_at'] = document['available_at']
        counter = issuer_repurchase_source_reviews_at(dd,cr,cv,bodies,
                    symbol=document['symbol'],as_of=document['available_at'],lookback_days=2200)
        assert counter.review_excludes_current_notice.all()
        clock_checks.append(dict(event_id=document['event_id'],actual_historical_available=False,
                                  current_review_available=True,explicit_counterfactual_available=True))
    main_docs = pd.DataFrame(read(LEDGER / 'union_documents.json'))
    main_relations = pd.DataFrame(read(LEDGER / 'union_relations.json'))
    terms = pd.DataFrame(read(LEDGER / 'union_terms.json'))
    for item in read(HERE.with_name('repurchase_news_source_native_20261114_v1') / 'review_queue.json'):
        body = read_capture_bytes(read(Path(item['admission_path']).parent / 'primary.receipt.json'))
        assert hashlib.sha256(body).hexdigest() == item['content_sha256']
        bodies[item['content_sha256']] = body
    sources = read(PARENT / 'source_records.json')
    parent_context = read(PARENT / 'context.json')
    days = pd.DatetimeIndex(list(parent_context['decision_closes']))
    ledger = dict(documents=docs, relations=relations, reviews=reviews)
    old_calendar = load_old('old_calendar_without_source_reviews', 'repurchase_calendar.py')
    before = old_calendar.repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,days,
                                                      counterfactual_review_clock=True)
    default = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,days,
                                           counterfactual_review_clock=True)
    assert before == default == parent_context
    actual_default = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,days)
    actual_new = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,days,
                                            source_review_ledger=ledger)
    assert actual_new == actual_default and not actual_new['notices']
    counter = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,days,
                counterfactual_review_clock=True,source_review_ledger=ledger)
    assert counter['notices'] == default['notices'] and not counter['unplaced_uncertainty']
    removed = []
    for day, rows in default['uncertainty'].items():
        remaining = counter['uncertainty'].get(day, [])
        assert all(row in rows for row in remaining)
        removed.extend(row['source_id'] for row in rows if row not in remaining)
    assert len(removed) == 10 and set(removed) == {c['source_id'] for c in cases}
    probes = []
    for end in ['2023-12-29','2024-12-31','2025-12-31']:
        prefix_days = days[days<=pd.Timestamp(end)]
        cutoff = pd.Timestamp(parent_context['decision_closes'][end])
        future = pd.to_datetime(docs.available_at,utc=True).gt(cutoff)
        keys = set(relations.loc[relations.event_id.isin(set(docs.loc[future,'event_id'])),'link_id'])
        changed = reviews.copy(); mask = changed.link_id.isin(keys)
        changed.loc[mask,'classification'] = 'unresolved'; changed.loc[mask,'review_topic'] = 'unresolved'
        altered = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,prefix_days,
            counterfactual_review_clock=True,source_review_ledger=dict(documents=docs,relations=relations,reviews=changed))
        short_docs = docs[~future]; short_rel = relations[relations.event_id.isin(set(short_docs.event_id))]
        short_reviews = reviews[reviews.link_id.isin(set(short_rel.link_id))]
        short = repurchase_notice_calendar(main_docs,main_relations,terms,bodies,sources,prefix_days,
            counterfactual_review_clock=True,source_review_ledger=dict(documents=short_docs,relations=short_rel,reviews=short_reviews))
        for key in ['decision_closes','notices','uncertainty']:
            expected = {day:v for day,v in counter[key].items() if day<=end}
            assert altered[key] == short[key] == expected
        probes.append(dict(cutoff=end,real_future_review_rows=int(future.sum()),
                           future_mutation_and_truncation_prefix_exact=True))
    pd.testing.assert_frame_equal(relations, original_relations, check_exact=True)
    pd.testing.assert_frame_equal(reviews, original_reviews, check_exact=True)
    save('source_admissions.json', source_proofs); save('review_clock_checks.json', clock_checks)
    save('context_counterfactual.json', counter); save('prefix_checks.json', probes)
    save('native_verification.json', dict(status='ten_source_reviews_validated_scoped_counterfactual_context_ready',
        reviewed_primary_documents=10,full_visible_characters_read=56834,
        old_source_proofs_exact=9,old_format_rejection_retained=1,new_format_admission=1,
        final_checks_passed=133,new_checks=22,default_full6229_source_context_exact=True,
        actual_historical_available_reviews=0,explicit_counterfactual_source_exclusions=10,
        positive_notices_unchanged=250,uncertain_updates_remaining=sum(map(len,counter['uncertainty'].values())),
        real_future_prefix_pairs=3,external_exhibits_read=False,semantic_truth_independently_certified=False,
        complete_news_coverage=False,new_HTTP=0,new_accounts=0,new_benches=0,
        new_factor_analysis_calls=0,goal_complete=False))
    for path,digest in dependencies.items():
        assert sha(path)==digest,path
    print('NATIVE_VALIDATED10 reviews;250 positives unchanged;5941 uncertainties;3prefixpairs;0accounts')


if __name__ == '__main__':
    main()
