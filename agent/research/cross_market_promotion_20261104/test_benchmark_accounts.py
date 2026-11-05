import copy
import json
from decimal import Decimal
import pytest
from research.cross_market_promotion_20261104.benchmark_accounts import control_weights,paired_target,plan_control
from research.cross_market_promotion_20261104.paper_ledger import Ledger,digest
from research.cross_market_promotion_20261104.market_inputs import sha
from research.cross_market_promotion_20261104.validation_accounts import build_plan
from research.cross_market_promotion_20261104.test_validation_accounts import ACCOUNT,bundle


def fixture(tmp_path,market='US'):
    source=tmp_path/'source.json'
    source.write_text(json.dumps({'members':{'A':{'eligible_for_reference_weights':True}},
                                  'forecast_deadline_utc':'2026-11-04T16:01:00Z'}))
    b=bundle();b.update(path=str(source),source_sha256=sha(source))
    parent=Ledger(ACCOUNT)
    events,_=build_plan(parent,b,ACCOUNT,'2026-11-04T16:00:00Z')
    for e in events:parent.apply(e)
    target=events[0];record=tmp_path/'parent.json';record.write_text(json.dumps({'events':events}))
    item={'event':target,'record_path':str(record),'record_sha256':sha(record)}
    policy={**ACCOUNT,'market':market,'parent_account':'parent','benchmark_protocol_sha256':'b'*64,
            'created_at':'2026-11-04T16:00:01Z','comparison':'matched_target_gross_equal_weight'}
    return Ledger(policy),parent,item,b


def test_matched_gross_is_equal_among_eligible_members_and_preserves_unknown():
    policy={**ACCOUNT,'symbols':['A','B','C'],'comparison':'matched_target_gross_equal_weight'}
    target={'weights':{'A':'.2','B':'.4','C':'0'},'marks':{'A':'10','B':'20','C':None}}
    source={'members':{s:{'eligible_for_reference_weights':s!='C'} for s in policy['symbols']}}
    assert control_weights(target,policy,source)=={'A':'0.300000000000000000','B':'0.300000000000000000','C':'0'}
    source['members']['C']['eligible_for_reference_weights']=True
    with pytest.raises(ValueError,match='no valid reference'):control_weights(target,policy,source)


def test_cash_candidate_can_be_compared_with_fixed_80_crypto():
    policy={**ACCOUNT,'market':'CRYPTO','symbols':['BTC','ETH'],'comparison':'fixed_80_equal_weight'}
    target={'weights':{'BTC':'0','ETH':'0'},'marks':{'BTC':'100','ETH':'10'}}
    assert list(control_weights(target,policy,{}).values())==['0.400000000000000000']*2
    policy['comparison']='matched_target_gross_equal_weight'
    assert sum(map(Decimal,control_weights(target,policy,{}).values()))==0


def test_bootstrap_uses_old_frozen_reference_before_future_entry_and_is_idempotent(tmp_path):
    control,parent,item,b=fixture(tmp_path)
    plan,status=plan_control(control,b,[item],'2026-11-04T16:00:02Z')
    assert len(plan)==1 and plan[0]['kind']=='target'
    assert plan[0]['marks']==item['event']['marks'] and plan[0]['execute_at']==item['event']['execute_at']
    for e in plan:control.apply(e)
    assert len(control.book.orders)==1 and not control.fills
    assert plan_control(control,b,[item],'2026-11-04T16:00:03Z')[0]==[]


def test_control_never_backfills_missed_entry_or_crypto_freeze(tmp_path):
    control,parent,item,b=fixture(tmp_path)
    with pytest.raises(ValueError,match='retrospective'):
        paired_target(control,item,'2026-11-05T14:30:00Z')
    control.policy['market']='CRYPTO'
    with pytest.raises(ValueError,match='quantity-freeze'):
        paired_target(control,item,'2026-11-04T16:01:01Z')


def test_identical_weights_get_same_fills_costs_and_nav_not_new_autonomous_targets(tmp_path):
    control,parent,item,b=fixture(tmp_path)
    for e in plan_control(control,b,[item],'2026-11-04T16:00:02Z')[0]:control.apply(e)
    new=bundle('2026-11-05','2026-11-05T21:05:00Z','c')
    for e in build_plan(parent,new,ACCOUNT,'2026-11-05T21:06:00Z')[0]:parent.apply(e)
    plan,_=plan_control(control,new,[item],'2026-11-05T21:06:01Z')
    assert not any(e['kind']=='target' for e in plan)
    for e in plan:control.apply(e)
    assert parent.cash==control.cash==Decimal('196.7976')
    assert parent.positions==control.positions and parent.equity()==control.equity()
    assert parent.fills[0]['fee']==control.fills[0]['fee']
    assert plan_control(control,new,[item],'2026-11-05T21:06:02Z')[0]==[]


def test_control_detects_source_revisions(tmp_path):
    control,parent,item,b=fixture(tmp_path)
    from pathlib import Path
    Path(b['path']).write_text('{}')
    with pytest.raises(ValueError,match='Source hash mismatch'):
        paired_target(control,item,'2026-11-04T16:00:02Z')
