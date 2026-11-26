from html import escape
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pytz import AmbiguousTimeError, NonExistentTimeError

from backtest.loaders import sec_filing_headers as owner

ACC='0000320193-22-000108'


def header(*,sic='ELECTRONIC COMPUTERS [3571]',accepted='20221027180114',extra=''):
    text=f'''<SEC-HEADER>{ACC}.hdr.sgml : 20221028
<ACCEPTANCE-DATETIME>{accepted}
ACCESSION NUMBER: {ACC}
CONFORMED SUBMISSION TYPE: 10-K
FILER:
 COMPANY DATA:
  COMPANY CONFORMED NAME: Apple Inc.
  CENTRAL INDEX KEY: 0000320193
  STANDARD INDUSTRIAL CLASSIFICATION: {sic}
{extra}
</SEC-HEADER>'''
    return text.encode()


def parse(body=None,**kwargs):
    return owner.parse_filing_header(body or header(),cik='320193',accession=ACC,**kwargs)


def test_primary_header_and_eastern_utc_availability():
    row=parse()
    assert row['sic']=='3571' and row['sic2']=='35'
    assert row['acceptance_utc']=='2022-10-27T22:01:14+00:00'
    assert row['available_at']=='2022-10-27T23:01:14+00:00'
    assert not row['historical_dissemination_certified']


def test_escaped_public_html_preserves_original_header():
    html=('<html><body><pre>'+escape(header().decode())+'</pre></body></html>').encode()
    assert parse(html)==parse()


def test_leading_zero_sic_group_preserved():
    row=parse(header(sic='AGRICULTURE [0100]'))
    assert row['sic2']=='01'


@pytest.mark.parametrize('sic',['','UNKNOWN SIC - 8880 [8880]','UNKNOWN [3571]',
                                'UNCLASSIFIED [9999]','NONOPERATING [9995]',
                                'MISSING [0000]','ONLY THREE DIGITS [357]'])
def test_unknown_classifications_not_invented(sic):
    row=parse(header(sic=sic))
    assert row['sic'] is None and row['sic2'] is None and row['unknown_reason']


def test_unknown_sic_does_not_borrow_co_registrant():
    extra='''FILER:
 COMPANY DATA:
  COMPANY CONFORMED NAME: Other Co
  CENTRAL INDEX KEY: 0000000001
  STANDARD INDUSTRIAL CLASSIFICATION: OTHER [1234]'''
    assert parse(header(sic='',extra=extra))['sic'] is None
    assert parse(header(extra=extra))['sic']=='3571'


@pytest.mark.parametrize('change',['partial','multiple','wrong_accession','wrong_form','wrong_cik',
                                  'duplicate_filer','missing_name','missing_clock'])
def test_invalid_or_ambiguous_header_is_rejected(change):
    data=header()
    if change=='partial':data=data.replace(b'</SEC-HEADER>',b'')
    elif change=='multiple':data+=data
    elif change=='wrong_accession':data=data.replace(b'ACCESSION NUMBER: '+ACC.encode(),b'ACCESSION NUMBER: 0000000001-22-000001')
    elif change=='wrong_form':data=data.replace(b'10-K',b'8-K')
    elif change=='wrong_cik':data=data.replace(b'CENTRAL INDEX KEY: 0000320193',b'CENTRAL INDEX KEY: 0000000001')
    elif change=='duplicate_filer':data=data.replace(b'</SEC-HEADER>',b'FILER:\n COMPANY CONFORMED NAME: Apple Inc.\n CENTRAL INDEX KEY: 0000320193\n</SEC-HEADER>')
    elif change=='missing_name':data=data.replace(b'COMPANY CONFORMED NAME:',b'UNRECOGNIZED:')
    elif change=='missing_clock':data=data.replace(b'<ACCEPTANCE-DATETIME>',b'<MISSING>')
    with pytest.raises(ValueError):parse(data)


def test_ambiguous_sic_remains_unknown_in_otherwise_valid_header():
    data=header().replace(b'</SEC-HEADER>',b'STANDARD INDUSTRIAL CLASSIFICATION: OTHER [1234]\n</SEC-HEADER>')
    assert parse(data)['sic'] is None


@pytest.mark.parametrize('clock,error',[('20221106013000',AmbiguousTimeError),('20220313023000',NonExistentTimeError)])
def test_ambiguous_or_nonexistent_new_york_clock_rejects(clock,error):
    with pytest.raises(error):parse(header(accepted=clock))


def test_winter_clock_uses_correct_utc_offset():
    assert parse(header(accepted='20221201180000'))['acceptance_utc']=='2022-12-01T23:00:00+00:00'


@pytest.mark.parametrize('value',['not-an-accession','../../escape','000032019322000108'])
def test_untrusted_accession_never_reaches_transport(value):
    with patch.object(owner,'throttled_get') as fetch:
        with pytest.raises(ValueError):owner.capture_filing_header('320193',value)
        fetch.assert_not_called()


def test_transport_uses_shared_sec_identity_throttle_and_one_request():
    url=owner.filing_header_url('320193',ACC)
    response=SimpleNamespace(url=url,status_code=403,headers={'Content-Type':'text/html'},content=b'denied')
    with patch.object(owner,'throttled_get',return_value=response) as fetch,patch.object(owner,'_user_agent',return_value='configured contact'),patch.object(owner,'_min_interval',return_value=.12):
        capture=owner.capture_filing_header('320193',ACC)
    fetch.assert_called_once()
    assert fetch.call_args.kwargs['host_key']=='sec'
    assert fetch.call_args.kwargs['min_interval']==1.
    assert fetch.call_args.kwargs['headers']['User-Agent']=='configured contact'
    assert capture.status_code==403 and capture.body==b'denied'
