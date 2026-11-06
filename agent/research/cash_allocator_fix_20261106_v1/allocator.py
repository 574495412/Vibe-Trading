"""US whole-share buy allocation with fee-aware residual cash completion."""
from decimal import Decimal as D
from agent.research.cross_market_promotion_20261104.validation_accounts import affordable_buys as proportional, fee


def affordable_buys(candidates, cash, policy):
    candidates=list(candidates);cash=D(cash)
    if cash<0:raise ValueError('Negative settled cash')
    for _,q,price,capacity,step,rule in candidates:
        if step!=1 or q!=int(q) or q<0 or q>capacity or price<=0 or D(rule.get('min_qty','1'))!=1 or D(rule.get('min_notional','0'))!=0:
            raise ValueError('This allocator accepts only capped US whole-share buys')
    allocated=proportional(candidates,cash,policy)
    def spend(q,price):return q*price+fee(q,price,policy) if q else D(0)
    left=cash-sum((spend(q,c[2]) for c,q in allocated),D(0))
    while True:
        options=[]
        for i,(c,q) in enumerate(allocated):
            if q>=c[1]:continue
            increment=spend(q+1,c[2])-spend(q,c[2])
            if increment<=left:
                gain=(2*(c[1]-q)-1)*c[2]**2
                options.append((-gain,c[0]['symbol'],i,increment))
        if not options:break
        _,_,i,increment=min(options)
        c,q=allocated[i];allocated[i]=(c,q+1);left-=increment
    assert left>=0
    return allocated
