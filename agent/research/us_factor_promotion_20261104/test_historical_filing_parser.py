import pytest

from .historical_filing_parser import original_values
from .test_original_filing_audit import document


def extract(raw):
    return original_values(raw,'123','2025-12-31','2025-01-01')


def test_official_dated_historical_namespace_preserves_same_facts():
    historical=document().replace('http://fasb.org/us-gaap/2025','http://fasb.org/us-gaap/2021-01-31')
    assert extract(historical)['values']==extract(document())['values']


@pytest.mark.parametrize('namespace',[
    'http://fasb.org.example/us-gaap/2021-01-31',
    'http://fasb.org/issuer-extension/2021-01-31',
    'http://fasb.org/us-gaap/2021-02-30',
    'http://fasb.org/us-gaap/2021-01-31/unverified',
])
def test_invalid_namespace_authority_path_and_date_are_rejected(namespace):
    with pytest.raises(ValueError):extract(document().replace('http://fasb.org/us-gaap/2025',namespace))
