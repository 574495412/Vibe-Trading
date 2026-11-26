"""Source-class admission prevents selective cases masquerading as coverage."""
from copy import deepcopy

import pytest

from backtest.loaders.issuer_policy_corpus import build_policy_disclosure_inventory


def row(n=1, **changes):
    value = dict(form='8-K', filingDate='2023-10-17',
                 acceptanceDateTime='2023-10-17T21:27:14Z',
                 accessionNumber=f'0000000001-23-{n:06d}',
                 primaryDocument='report.htm', items='8.01,9.01')
    return {**value, **changes}


def table(rows):
    return {key: [r[key] for r in rows] for key in row()}


def source(rows, files=None):
    return dict(cik=1, filings=dict(recent=table(rows), files=files or []))


def inventory(rows=None, *, submissions=None, archives=None, end='2026-09-30'):
    return build_policy_disclosure_inventory(submissions or source(rows or []), archives or {},
                                            cik='0000000001', coverage_start='2022-01-01', coverage_end=end)


def test_exact_class_clock_and_no_policy_or_return_inference():
    out = inventory([row(), row(2, items='2.02,9.01'), row(3, form='10-K')])
    assert len(out['candidates']) == 1
    item = out['candidates'][0]
    assert item['ready_for_source_review'] and not item['policy_association_admitted']
    assert item['modeled_available_at'] == '2023-10-17T22:27:14+00:00'
    assert item['source_url'].endswith('/1/000000000123000001/report.htm')
    assert out['excluded_original_non_target_rows'] == 1
    assert not out['continuous_news_coverage'] and out['new_policy_events_certified'] == 0


def test_coearnings_is_explicit_not_independent_alpha():
    item = inventory([row(items='2.02,8.01,9.01')])['candidates'][0]
    assert item['co_earnings'] and item['ready_for_source_review']


def test_amendments_preserved_without_new_event_or_inherited_link():
    item = inventory([row(form='8-K/A')])['candidates'][0]
    assert not item['ready_for_source_review']
    assert item['reasons'] == ['amendment_requires_version_link']


@pytest.mark.parametrize('items', ['', '8.010', '8.01,8.01', None])
def test_unknown_items_remain_candidates(items):
    item = inventory([row(items=items)])['candidates'][0]
    assert 'unknown_item_classification' in item['reasons']
    assert not item['ready_for_source_review'] and item['co_earnings'] is None


@pytest.mark.parametrize('clock', ['', None, '2023-10-17T21:27:14', '2023-10-18T21:27:14Z'])
def test_bad_clock_cannot_be_repaired_by_filing_or_report_date(clock):
    item = inventory([row(acceptanceDateTime=clock)])['candidates'][0]
    assert not item['ready_for_source_review'] and item['modeled_available_at'] is None


def test_identical_copies_dedup_conflicting_excluded_version_does_not_erase():
    assert len(inventory([row(), row()])['candidates']) == 1
    out = inventory([row(), row(items='2.02,9.01')])
    assert len(out['candidates']) == 2
    assert all('conflicting_accession_versions' in r['reasons'] for r in out['candidates'])
    assert not any(r['ready_for_source_review'] for r in out['candidates'])


def test_future_distinct_accessions_do_not_change_earlier_inventory():
    past = inventory([row()], end='2023-12-31')
    future = row(2, filingDate='2024-01-03', acceptanceDateTime='2024-01-03T18:00:00Z')
    assert inventory([future, row()], end='2023-12-31') == past | {'source_rows': 2}


def test_declared_missing_and_conflicting_archives_remain_uncertain():
    name = 'CIK0000000001-submissions-001.json'
    meta = dict(name=name, filingFrom='2022-01-01', filingTo='2022-12-31', filingCount=1)
    src = source([row()], [meta])
    out = inventory(submissions=src)
    assert not out['declared_archives_complete'] and out['chunks'][0]['status'] == 'missing_archive'
    out = inventory(submissions=src, archives={name: table([row(2)])})
    assert out['chunks'][0]['status'] == 'metadata_date_conflict'
    assert out['chunks'][0]['end'] == '2023-10-17'
    assert not out['declared_archives_complete']


@pytest.mark.parametrize('document', ['../report.htm', '/report.htm', 'report.htm?a=1', '', None])
def test_source_url_must_use_literal_safe_primary_filename(document):
    item = inventory([row(primaryDocument=document)])['candidates'][0]
    assert item['source_url'] is None and 'unknown_primary_document' in item['reasons']


def test_bad_identity_parallel_columns_and_undeclared_archives_rejected():
    src = source([row()]); src['cik'] = 2
    with pytest.raises(ValueError, match='issuer'):
        inventory(submissions=src)
    src = source([row()]); src['filings']['recent']['items'] = []
    with pytest.raises(ValueError):
        inventory(submissions=src)
    with pytest.raises(ValueError, match='Undeclared'):
        inventory([row()], archives={'unlisted.json': table([row()])})


def test_does_not_mutate_source():
    src = source([row()]); before = deepcopy(src)
    inventory(submissions=src)
    assert src == before
