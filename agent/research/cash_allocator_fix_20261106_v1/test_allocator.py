from decimal import Decimal as D
from random import Random
from .allocator import affordable_buys
from agent.research.cross_market_promotion_20261104.validation_accounts import affordable_buys as old

POLICY={'fee_bps':'30','minimum_fee':'1'}
def candidate(symbol,qty,price):
    return ({'symbol':symbol},D(qty),D(price),D(qty),D(1),{'min_qty':'1','min_notional':'0'})
def cost(q,px):return q*px+max(D(1),q*px*D('.003')) if q else D(0)

def test_small_shortfall_does_not_drop_every_single_share():
    cs=[candidate('A',1,5000),candidate('B',1,5000)]
    assert sum(q for c,q in old(cs,D(10000),POLICY))==0
    result=affordable_buys(cs,D(10000),POLICY)
    assert [q for c,q in result]==[1,0]
    assert sum(cost(q,c[2]) for c,q in result)==5015

def test_fee_increment_and_target_caps():
    cs=[candidate('A',10,100)]
    assert affordable_buys(cs,D('902.70'),POLICY)[0][1]==9
    assert affordable_buys(cs,D('100000'),POLICY)[0][1]==10
    assert affordable_buys(cs,D('100'),POLICY)[0][1]==0
    assert affordable_buys([],D(0),POLICY)==[]

def test_random_budget_capacity_and_no_affordable_remainder():
    rng=Random(614)
    for _ in range(150):
        cs=[candidate(str(i),rng.randint(1,20),rng.randint(2,700)) for i in range(rng.randint(1,12))]
        cash=D(rng.randint(0,10000));result=affordable_buys(cs,cash,POLICY)
        used=sum(cost(q,c[2]) for c,q in result);assert used<=cash
        for c,q in result:
            assert 0<=q<=c[1] and q==int(q)
            if q<c[1]:assert cost(q+1,c[2])-cost(q,c[2])>cash-used
        assert affordable_buys(list(reversed(cs)),cash,POLICY)==list(reversed(result))
