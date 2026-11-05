import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('us_original_filing_audit', Path(__file__).with_name('original_filing_audit.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_values = module.original_values


def document(extra='', income_attributes='', income='50'):
    return '''<html xmlns:us-gaap="http://fasb.org/us-gaap/2025">
    <xbrli:context id="annual"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000000123</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
    <xbrli:context id="instant"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000000123</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period></xbrli:context>
    <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
    <ix:nonFraction name="us-gaap:NetCashProvidedByUsedInOperatingActivities" contextRef="annual" unitRef="usd" scale="3" format="ixt:num-dot-decimal">1,234</ix:nonFraction>
    <ix:nonFraction name="us-gaap:Assets" contextRef="instant" unitRef="usd" scale="6">6</ix:nonFraction>
    <ix:nonFraction name="us-gaap:NetIncomeLoss" contextRef="annual" unitRef="usd" scale="3" sign="-" ''' + income_attributes + '>' + income + '</ix:nonFraction>' + extra + '</html>'


def extract(raw):
    return original_values(raw, '123', '2025-12-31', '2025-01-01')


def test_scale_sign_and_parent_income_not_consolidated_profit():
    raw = document(extra='<ix:nonFraction name="us-gaap:ProfitLoss" contextRef="annual" unitRef="usd">999</ix:nonFraction>')
    assert extract(raw)['values'] == {'cfo': ['1234000'], 'income': ['-50000'], 'assets': ['6000000']}


def test_wrong_entity_and_period_do_not_look_like_valid_facts():
    assert extract(document().replace('0000000123', '0000000456'))['values'] == {'cfo': [], 'income': [], 'assets': []}
    assert extract(document().replace('2025-01-01', '2025-04-01'))['values']['cfo'] == []


def test_segment_dimensions_are_not_consolidated_totals():
    raw = document().replace('</xbrli:entity>', '<xbrli:segment><xbrldi:explicitMember dimension="x:SegmentAxis">x:SegmentA</xbrldi:explicitMember></xbrli:segment></xbrli:entity>')
    assert extract(raw)['values'] == {'cfo': [], 'income': [], 'assets': []}


def test_nil_unknown_format_and_wrong_currency_remain_missing():
    assert extract(document(income_attributes='xsi:nil="true"'))['values']['income'] == []
    assert extract(document(income_attributes='format="ixt:num-comma-decimal"', income='1.234'))['values']['income'] == []
    assert extract(document().replace('iso4217:USD', 'iso4217:EUR'))['values'] == {'cfo': [], 'income': [], 'assets': []}


def test_conflicting_facts_are_retained_for_rejection():
    raw = document(extra='<ix:nonFraction name="us-gaap:Assets" contextRef="instant" unitRef="usd" scale="6">7</ix:nonFraction>')
    assert extract(raw)['values']['assets'] == ['6000000', '7000000']


