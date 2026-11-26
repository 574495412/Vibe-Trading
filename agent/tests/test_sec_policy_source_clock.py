"""Source clock placement must not imply semantic or amendment admission."""
from copy import deepcopy
from html import escape
import pytest
from pytz.exceptions import AmbiguousTimeError
from backtest.loaders.sec_policy_documents import policy_source_acceptance_clock
from .test_sec_policy_documents import after_hours_fixture


@pytest.mark.parametrize('amendment', [False, True])
def test_clock_only_source_preserves_rejections_and_never_admits_semantics(amendment):
    header, _, event = after_hours_fixture()
    if amendment:
        header = header.replace(b'SUBMISSION TYPE: 8-K', b'SUBMISSION TYPE: 8-K/A')
        header = header.replace(b'&lt;TYPE&gt;8-K', b'&lt;TYPE&gt;8-K/A')
        event['form'] = '8-K/A'
        event['reasons'].insert(0, 'amendment_requires_version_link')
    original = deepcopy(event)
    proof = policy_source_acceptance_clock(header, event=event)
    assert event == original
    assert proof['source_clock_validated']
    assert proof['published_at'] == '2023-10-17T22:27:14+00:00'
    assert proof['original_metadata_reasons'] == event['reasons']
    assert proof['amendment_version_link_required'] == amendment
    assert not proof['primary_document_admitted']
    assert not proof['semantic_review_available']
    assert not proof['historical_first_seen_certified']


@pytest.mark.parametrize('key,value', [
    ('accepted_source', None), ('accepted_source', '2023-10-17T22:27:14'),
    ('accepted_source', '2023-10-17T18:27:14Z'),
    ('published_at', '2023-10-17T21:27:14Z'),
    ('modeled_available_at', '2023-10-17T22:27:14Z'),
    ('filing_date', '2023-10-19'), ('cik', '0000002488'),
    ('form', '10-K'), ('primary_document', 'other.htm'),
    ('source_url', 'https://example.com/other.htm'), ('items', '2.02'),
])
def test_exact_identity_and_clocks_are_required(key, value):
    header, _, event = after_hours_fixture()
    event[key] = value
    with pytest.raises(ValueError):
        policy_source_acceptance_clock(header, event=event)


@pytest.mark.parametrize('before,after', [
    ('</SEC-HEADER>', ''),
    ('<ACCEPTANCE-DATETIME>20231017182714', '<ACCEPTANCE-DATETIME>20231105013000'),
    ('CENTRAL INDEX KEY: 0001045810', 'CENTRAL INDEX KEY: 0000002488'),
    ('ITEM INFORMATION: 8.01', 'ITEM INFORMATION: 2.02'),
    ('<FILENAME>nvda-20231017.htm', '<FILENAME>wrong.htm'),
    ('</SEC-HEADER>', 'FILER:\nCOMPANY CONFORMED NAME: Duplicate\nCENTRAL INDEX KEY: 0001045810\n</SEC-HEADER>'),
])
def test_ambiguous_and_mismatched_original_headers_reject(before, after):
    header, _, event = after_hours_fixture()
    header = header.replace(escape(before).encode(), escape(after).encode())
    with pytest.raises((ValueError, AmbiguousTimeError)):
        policy_source_acceptance_clock(header, event=event, allow_exact_coregistrant=True)


def test_coregistrant_contract_is_explicit_and_target_is_not_inferred():
    header, _, event = after_hours_fixture()
    extra = 'FILER:\nCOMPANY CONFORMED NAME: Other\nCENTRAL INDEX KEY: 0000002488\n'
    header = header.replace(escape('</SEC-HEADER>').encode(), escape(extra+'</SEC-HEADER>').encode())
    with pytest.raises(ValueError):
        policy_source_acceptance_clock(header, event=event)
    proof = policy_source_acceptance_clock(header, event=event, allow_exact_coregistrant=True)
    assert len(proof['source_filers']) == 2
    with pytest.raises(ValueError):
        policy_source_acceptance_clock(header, event=event, allow_exact_coregistrant='true')
