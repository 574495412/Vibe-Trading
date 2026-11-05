import copy
import hashlib
from decimal import Decimal
import pytest
from research.cross_market_promotion_20261104.independent_audit import reconstruct,paired_comparisons
from research.cross_market_promotion_20261104.paper_ledger import Ledger
from research.cross_market_promotion_20261104.test_paper_ledger import POLICY,event,target,fill


def completed_path():
    ledger=Ledger(POLICY)
    events=[target(),fill(),
            event('m1','mark','05',marks={'A':'2.1'}),
            event('div','dividend_entitlement','06',symbol='A',entitlement_at='2026-11-06T00:00:00Z',eligible_quantity='400',net_per_share='0.1'),
            target('sell_signal','06','07','0'),fill('sell','sell_signal:A','07',settles_day='09'),
            event('m2','mark','07',marks={'A':'2'}),
            event('m3','mark','09',marks={'A':'2'}),
            event('paid','dividend_payment','10',entitlement_id='div',amount='40'),
            event('m4','mark','10',marks={'A':'2'})]
    for e in events:ledger.apply(e)
    return ledger


def test_hand_calculated_cash_dividends_fees_and_drawdown():
    ledger=completed_path()
    result=reconstruct(POLICY,ledger.events,ledger.snapshot(),verify_sources=False)
    # 1000 - 800 - 4 + 800 - 4 + 40 = 1032; day5 NAV 196+400*2.1=1036.
    assert result['cash']=='1032.0' and result['total_fees']=='8'
    assert Decimal(result['net_return'])==Decimal('.032')
    assert abs(Decimal(result['max_close_drawdown'])-Decimal(4)/1036)<Decimal('1e-27')


def test_initial_orders_do_not_become_observed_zero_return():
    ledger=Ledger(POLICY);ledger.apply(target())
    result=reconstruct(POLICY,ledger.events,ledger.snapshot(),verify_sources=False)
    assert result['net_return'] is None and result['max_close_drawdown'] is None
    assert result['performance_status']=='NO_COMPLETED_FORWARD_OUTCOME'


def test_independent_audit_rejects_manipulated_cash_fee_side_and_nonfinite():
    ledger=completed_path()
    for mode in ['cash','fee','side','nonfinite']:
        snapshot=ledger.snapshot()
        if mode=='cash':snapshot['cash']='1033'
        if mode=='fee':snapshot['fills'][0]['fee']='0'
        if mode=='side':snapshot['orders']['signal:A']['request']['side']='sell'
        if mode=='nonfinite':snapshot['equity']='NaN'
        with pytest.raises(ValueError):reconstruct(POLICY,ledger.events,snapshot,verify_sources=False)


def test_audit_rejects_duplicate_economic_dividend_under_another_id():
    ledger=completed_path();events=copy.deepcopy(ledger.events)
    events.insert(4,{**events[3],'id':'second_claim'})
    with pytest.raises(ValueError,match='Duplicate economic'):
        reconstruct(POLICY,events,ledger.snapshot(),verify_sources=False)


def test_audit_checks_actual_source_bytes(tmp_path):
    source=tmp_path/'capture.json';source.write_text('{}')
    ledger=Ledger(POLICY);e=target();e.update(source_path=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    ledger.apply(e)
    assert reconstruct(POLICY,ledger.events,ledger.snapshot())['verified_source_files']==1
    source.write_text('{"changed":true}')
    with pytest.raises(ValueError,match='source bytes changed'):reconstruct(POLICY,ledger.events,ledger.snapshot())


def test_comparison_requires_identical_costs_sources_dates_and_gross():
    ledger=completed_path();parent=reconstruct(POLICY,ledger.events,ledger.snapshot(),verify_sources=False)
    control=copy.deepcopy(parent)
    for t in control['targets']:t.update(parent_id=t['id'],id='control:'+t['id'])
    definition={'id':'control','parent_account':'candidate','comparison':'matched_target_gross_equal_weight'}
    def compare(c):return paired_comparisons({'candidate':parent,'control':c},[definition])['control']
    matched=compare(control)
    assert matched['matched_mark_count']==4 and Decimal(matched['net_return_difference'])==0
    changed=copy.deepcopy(control);changed['comparison_policy']['fee_bps']='0'
    assert compare(changed)['status']=='COST_CAPITAL_OR_UNIVERSE_MISMATCH'
    changed=copy.deepcopy(control);changed['observed_curve'].pop(0)
    assert compare(changed)['status']=='UNPAIRED_VALUATION_DATES'
    changed=copy.deepcopy(control);changed['targets'][0]['target_gross']='.7'
    assert compare(changed)['status']=='EXECUTION_SOURCE_OR_GROSS_MISMATCH'
    changed=copy.deepcopy(control);changed['targets'][0]['source_sha256']='different'
    assert compare(changed)['status']=='EXECUTION_SOURCE_OR_GROSS_MISMATCH'
