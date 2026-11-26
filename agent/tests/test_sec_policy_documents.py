from html import escape

import pytest

from backtest.loaders.sec_policy_documents import (
    admit_policy_header, admit_policy_document, policy_review_hits,
    recover_policy_acceptance_clock,
)


def fixture():
    sgml = '''<SEC-HEADER>
<ACCEPTANCE-DATETIME>20231017172714
ACCESSION NUMBER: 0001045810-23-000217
CONFORMED SUBMISSION TYPE: 8-K
FILED AS OF DATE: 20231017
ITEM INFORMATION: 8.01
FILER:
COMPANY CONFORMED NAME: NVIDIA CORP
CENTRAL INDEX KEY: 0001045810
</SEC-HEADER>
<DOCUMENT>
<TYPE>8-K
<FILENAME>nvda-20231017.htm
</DOCUMENT>'''
    event = dict(cik='0001045810', accession='0001045810-23-000217', form='8-K',
                 filing_date='2023-10-17', items='8.01', ready_for_source_review=True,
                 reasons=[], primary_document='nvda-20231017.htm',
                 source_url='https://www.sec.gov/Archives/edgar/data/1045810/000104581023000217/nvda-20231017.htm',
                 published_at='2023-10-17T21:27:14Z', modeled_available_at='2023-10-17T22:27:14Z')
    return ('<html><pre>'+escape(sgml)+'</pre></html>').encode(), b'<html>FORM 8-K Item 8.01 Other Events. Export controls require a license.</html>', event


def after_hours_fixture():
    header, body, event = fixture()
    header = header.replace(b'20231017172714', b'20231017182714')
    header = header.replace(b'FILED AS OF DATE: 20231017', b'FILED AS OF DATE: 20231018')
    event.update(filing_date='2023-10-18', accepted_source='2023-10-17T22:27:14Z',
                 published_at=None, modeled_available_at=None,
                 reasons=['acceptance_date_conflict'], ready_for_source_review=False)
    return header, body, event


def test_original_header_dates_can_be_independently_verified_without_mutating_metadata():
    from copy import deepcopy
    header, body, event = after_hours_fixture()
    original = deepcopy(event)
    recovered = recover_policy_acceptance_clock(header, event=event)
    assert event == original
    candidate = recovered['event']
    proof = recovered['header_admission']
    assert candidate['published_at'] == '2023-10-17T22:27:14+00:00'
    assert candidate['modeled_available_at'] == '2023-10-17T23:27:14+00:00'
    assert proof['header_filing_date'] == '2023-10-18'
    assert proof['header_acceptance_local_date'] == '2023-10-17'
    assert proof['filing_date_differs_from_acceptance']
    assert not recovered['primary_document_admitted']
    assert not recovered['semantic_review_available']
    assert not recovered['historical_first_seen_certified']
    # The default historical contract still rejects even the derived candidate.
    with pytest.raises(ValueError):
        admit_policy_document(header, body, event=candidate)
    admitted = admit_policy_document(header, body, event=candidate,
                                     allow_header_verified_date_difference=True)
    assert admitted['original_primary_validated']
    assert not admitted['policy_association_admitted']


@pytest.mark.parametrize('key,value', [
    ('accepted_source', None), ('accepted_source', '2023-10-17T22:27:14'),
    ('accepted_source', '2023-10-17T18:27:14Z'),
    ('filing_date', '2023-10-19'), ('cik', '0000002488'),
    ('form', '8-K/A'), ('primary_document', 'other.htm'),
    ('items', '2.02'), ('ready_for_source_review', True),
    ('published_at', '2023-10-17T22:27:14Z'),
    ('modeled_available_at', '2023-10-17T23:27:14Z'),
    ('reasons', ['amendment_requires_version_link', 'acceptance_date_conflict']),
    ('reasons', []),
])
def test_clock_recovery_never_repairs_other_gaps_or_borrows_filing_date(key, value):
    header, _, event = after_hours_fixture()
    event[key] = value
    with pytest.raises(ValueError):
        recover_policy_acceptance_clock(header, event=event)


@pytest.mark.parametrize('value', ['true', 1, None])
def test_independent_date_contract_requires_explicit_boolean(value):
    header, _, event = fixture()
    with pytest.raises(ValueError):
        admit_policy_header(header, event=event, allow_header_verified_date_difference=value)


def test_admission_retains_source_and_no_trade_direction():
    header, body, event = fixture()
    result = admit_policy_document(header, body, event=event)
    assert result['original_primary_validated']
    assert not result['policy_association_admitted']
    assert not result['external_exhibits_included']
    assert result['published_at'] == '2023-10-17T21:27:14+00:00'


@pytest.mark.parametrize('key,value', [
    ('form', '8-K/A'), ('cik', '0000002488'), ('accession','0001045810-23-000221'),
    ('filing_date','2023-10-18'), ('published_at','2023-10-17T17:27:14Z'),
    ('modeled_available_at','2023-10-17T21:27:14Z'), ('published_at','2023-10-17'),
    ('items','2.02'), ('ready_for_source_review',False), ('reasons',['clock conflict']),
    ('primary_document','../wrong.htm'), ('source_url','https://example.com/nvda.htm'),
])
def test_exact_identity_and_clock(key, value):
    header, body, event = fixture(); event[key] = value
    with pytest.raises(ValueError):admit_policy_document(header, body, event=event)


@pytest.mark.parametrize('before,after', [
    ('CENTRAL INDEX KEY: 0001045810','CENTRAL INDEX KEY: 0000002488'),
    ('ITEM INFORMATION: 8.01','ITEM INFORMATION: 2.02'),
    ('<TYPE>8-K','<TYPE>EX-99.1'),
    ('<FILENAME>nvda-20231017.htm','<FILENAME>wrong.htm'),
    ('<ACCEPTANCE-DATETIME>20231017172714','<ACCEPTANCE-DATETIME>20231017162714'),
    ('CONFORMED SUBMISSION TYPE: 8-K','CONFORMED SUBMISSION TYPE: 8-K/A'),
    ('</SEC-HEADER>',''),
    ('</SEC-HEADER>','FILER:\nCOMPANY CONFORMED NAME: Other\nCENTRAL INDEX KEY: 0000002488\n</SEC-HEADER>'),
])
def test_header_mismatches(before, after):
    header,body,event=fixture()
    header=header.replace(escape(before).encode(),escape(after).encode())
    with pytest.raises(ValueError):admit_policy_document(header,body,event=event)


def test_hidden_words_and_visible_form_guard():
    header, _, event=fixture()
    body=b'<html>FORM 8-K Item 8.01 Other Events. No modeled score.<div hidden>tariff</div><script>sanctions</script></html>'
    result=admit_policy_document(header,body,event=event)
    hits=policy_review_hits(result['visible_text'])
    assert hits['hits']==[] and hits['no_hit_is_not_no_event']
    with pytest.raises(ValueError):admit_policy_document(header,b'<html>Access Denied</html>',event=event)


def test_literal_hits_preserve_qualifiers_and_do_not_admit_relationship():
    text='Regulatory approval has NOT been granted. Export controls may not affect us. Antitrust is boilerplate.'
    result=policy_review_hits(text)
    assert result['keyword_hit_count']==3
    assert not result['policy_association_admitted'] and not result['sentiment_assigned']
    for hit in result['hits']:assert text[hit['start']:hit['end']]==hit['evidence']


def test_unknown_inputs_fail():
    header,body,event=fixture()
    with pytest.raises(ValueError):admit_policy_document(b'',body,event=event)
    with pytest.raises(ValueError):policy_review_hits('')


def test_real_source_style_heading_period_is_not_a_different_item():
    header,body,event=fixture()
    revised=body.replace(b'Item 8.01',b'Item. 8.01')
    result=admit_policy_document(header,revised,event=event)
    assert result['original_primary_validated'] and not result['policy_association_admitted']
    with pytest.raises(ValueError):
        admit_policy_document(header,body.replace(b'Item 8.01',b'Item. 8.02'),event=event)


@pytest.mark.parametrize('heading', [b'Item 8. 01', b'Item. 8 . 01'])
def test_internal_heading_whitespace_is_format_only(heading):
    header, body, event = fixture()
    proof = admit_policy_document(header, body.replace(b'Item 8.01', heading), event=event)
    assert proof['original_primary_validated']


@pytest.mark.parametrize('heading', [b'Item 8.010', b'Item 8.02', b'Item 8. 02'])
def test_internal_heading_space_does_not_admit_different_items(heading):
    header, body, event = fixture()
    with pytest.raises(ValueError):
        admit_policy_document(header, body.replace(b'Item 8.01', heading), event=event)


def cofiling(header, extra):
    return header.replace(escape('</SEC-HEADER>').encode(),escape(extra+'</SEC-HEADER>').encode())


def test_exact_coregistrant_is_opt_in_and_does_not_admit_company_relationship():
    header,body,event=fixture()
    header=cofiling(header,'FILER:\nCOMPANY CONFORMED NAME: Other Subsidiary\nCENTRAL INDEX KEY: 0000002488\n')
    with pytest.raises(ValueError):admit_policy_header(header,event=event)
    proof=admit_policy_document(header,body,event=event,allow_exact_coregistrant=True)
    assert proof['filer_name']=='NVIDIA CORP' and proof['source_has_multiple_filers']
    assert [r['cik']for r in proof['source_filers']]==['0001045810','0000002488']
    assert proof['target_is_sole_document_subject_certified']is False
    assert proof['policy_association_admitted']is False


@pytest.mark.parametrize('extra',[
    'FILER:\nCOMPANY CONFORMED NAME: Same\nCENTRAL INDEX KEY: 0001045810\n',
    'FILER:\nCOMPANY CONFORMED NAME: Missing CIK\n',
    'FILER:\nCENTRAL INDEX KEY: 0000002488\n',
    'FILER:\nCOMPANY CONFORMED NAME: Ambiguous\nCENTRAL INDEX KEY: 0000002488\nCENTRAL INDEX KEY: 0000882184\n',
    'FILER:\nCOMPANY CONFORMED NAME: Invalid\nCENTRAL INDEX KEY: 12345678901\n',
    'FILER:\nCOMPANY CONFORMED NAME: Invalid\nCENTRAL INDEX KEY: 0000000000\n',
])
def test_coregistrant_ambiguity_cannot_be_repaired_by_opt_in(extra):
    header,_,event=fixture();header=cofiling(header,extra)
    with pytest.raises(ValueError):admit_policy_header(header,event=event,allow_exact_coregistrant=True)


def test_expected_cik_cannot_be_borrowed_from_subject_company_or_missing_filer():
    header,_,event=fixture()
    header=header.replace(escape('FILER:').encode(),escape('SUBJECT COMPANY:').encode())
    header=cofiling(header,'FILER:\nCOMPANY CONFORMED NAME: Other\nCENTRAL INDEX KEY: 0000002488\n')
    with pytest.raises(ValueError):admit_policy_header(header,event=event,allow_exact_coregistrant=True)


def test_source_order_does_not_select_another_filers_name():
    header,_,event=fixture()
    # The correct filer is second; first-match selection would be wrong.
    original='FILER:\nCOMPANY CONFORMED NAME: NVIDIA CORP\nCENTRAL INDEX KEY: 0001045810\n'
    replacement='FILER:\nCOMPANY CONFORMED NAME: Other\nCENTRAL INDEX KEY: 0000002488\n'+original
    header=header.replace(escape(original).encode(),escape(replacement).encode())
    proof=admit_policy_header(header,event=event,allow_exact_coregistrant=True)
    assert proof['filer_name']=='NVIDIA CORP'


def test_contract_flags_cannot_be_truthy_strings():
    header,_,event=fixture()
    with pytest.raises(ValueError):admit_policy_header(header,event=event,allow_exact_coregistrant='true')
