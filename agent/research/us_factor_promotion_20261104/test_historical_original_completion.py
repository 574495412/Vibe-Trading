import pytest

from .test_original_filing_audit import document
from .verify_historical_original_completion import independent_values


def extract(raw):
    return independent_values(raw.encode(),'0000000123','2025-12-31','2025-01-01')


def test_independent_original_parser_scale_sign_and_entity_values():
    assert extract(document())=={'cfo':'1234000','income':'-50000','assets':'6000000'}


@pytest.mark.parametrize('old,new',[
    ('0000000123','0000000456'),('iso4217:USD','iso4217:EUR'),
    ('2025-01-01','2025-04-01'),
    ('</xbrli:entity>','<xbrli:segment><xbrldi:explicitMember dimension="x:SegmentAxis">x:SegmentA</xbrldi:explicitMember></xbrli:segment></xbrli:entity>'),
])
def test_irrelevant_entity_currency_period_or_segment_is_not_a_match(old,new):
    with pytest.raises(ValueError,match='Missing or conflicting'):
        extract(document().replace(old,new))


def test_conflicting_asset_values_are_not_silently_selected():
    raw=document(extra='<ix:nonFraction name="us-gaap:Assets" contextRef="instant" unitRef="usd" scale="6">7</ix:nonFraction>')
    with pytest.raises(ValueError,match='Missing or conflicting'):extract(raw)
