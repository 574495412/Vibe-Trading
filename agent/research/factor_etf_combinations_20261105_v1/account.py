"""Isolated cash account model. Orders never leave this offline process.

Uses the existing research contract's whole shares, cash constraints, next-open
prices and day expiry. Explicit small ledger makes long histories auditable
without changing the admitted paper engine. Native engine parity not claimed.
"""
from decimal import Decimal, localcontext, ROUND_FLOOR
import hashlib
import json

D = lambda x: Decimal(str(x))


def floor(x): return int(x.to_integral_value(rounding=ROUND_FLOOR))
def event_hash(previous, event):
    body = json.dumps(event,sort_keys=True,separators=(',',':'),allow_nan=False)
    return hashlib.sha256((previous+'\n'+body).encode()).hexdigest()


def simulate(name, cost, data, formation, sessions, settle, pay):
    with localcontext() as ctx:
        ctx.prec = 40
        return _simulate(name,cost,data,formation,sessions,settle,pay)


def _simulate(name,cost,data,formation,sessions,settle,pay):
    symbols = sorted(data['prices']); cash=D(100000); positions={s:0 for s in symbols}
    receivables={}; events=[]; curve=[]; orders=[]; last_hash='0'*64
    fee_rate=D(cost['fee_bps'])/10000; slip=D(cost['slippage_bps'])/10000; minimum=D(cost['minimum_fee'])
    def emit(event):
        nonlocal last_hash
        last_hash=event_hash(last_hash,event);events.append({**event,'hash':last_hash})
    prior='2014-12-31'; prior_nav=D(100000)
    for day in sessions:
        # Settlement/pay-date close is intentionally not available at today's open.
        for key,r in list(receivables.items()):
            if r['due'] is not None and r['due'] < day:
                cash+=D(r['amount']);emit({'day':day,'phase':'open','kind':'release','id':key,'amount':r['amount']});del receivables[key]
        for s in symbols:
            action=data['dividends'][s].get(day)
            if action:
                amount=D(action['amount'])*D('.7')*positions[s];key=s+':div:'+day
                receivables[key]={'kind':'dividend','amount':str(amount),'due':pay[s,day]}
                emit({'day':day,'phase':'preopen','kind':'dividend','id':key,'symbol':s,'quantity':positions[s],
                      'amount':str(amount),'per_share':action['amount'],'due':pay[s,day]})
        if prior in formation and (not name.endswith('_buyhold') or prior=='2014-12-31'):
            weights=formation[prior]['weights'][name]
            desired={s:floor(D(weights.get(s,0))*prior_nav/D(data['prices'][s][prior]['close'])) for s in symbols}
            # Desired quantity is frozen at the previous close, before today's prices.
            diffs={s:desired[s]-positions[s] for s in symbols}
            for side in [-1,1]:
                for s in symbols:
                    signed=diffs[s]
                    if signed*side<=0: continue
                    bar=data['prices'][s][day];old=data['prices'][s][prior]
                    cap=floor(D(old['volume'])*D('.001')) if D(bar['volume'])>0 else 0
                    requested=abs(signed);q=min(requested,cap)
                    price=D(bar['open'])*(1+slip*side)
                    if side==1:
                        q=min(q,floor(cash/(price*(1+fee_rate))))
                    else:
                        if cash < minimum:q=0
                        else:q=min(q,floor(cash/(price*fee_rate)))
                    q=max(0,q)
                    while q and (q*price+max(minimum,q*price*fee_rate) if side==1 else max(minimum,q*price*fee_rate)) > cash:
                        q-=1
                    order={'decision_day':prior,'day':day,'symbol':s,'side':side,'prior_nav':str(prior_nav),
                           'weight':str(weights.get(s,0)),'desired':desired[s],'requested':requested,
                           'capacity':cap,'filled':q,'expired':requested-q,'price':str(price)}
                    orders.append(order)
                    if not q:continue
                    notional=q*price;fee=max(minimum,notional*fee_rate);positions[s]+=side*q
                    cash-=fee
                    due=None
                    if side==1:cash-=notional
                    else:
                        due=settle[day];key=s+':sale:'+day
                        receivables[key]={'kind':'sale','amount':str(notional),'due':due}
                    emit({'day':day,'phase':'open','kind':'fill','symbol':s,'side':side,'quantity':q,'price':str(price),
                          'fee':str(fee),'due':due,'slippage':str(q*D(bar['open'])*slip)})
        for key,r in list(receivables.items()):
            if r['due'] is not None and r['due']<=day:
                cash+=D(r['amount']);emit({'day':day,'phase':'close','kind':'release','id':key,'amount':r['amount']});del receivables[key]
        market=sum(positions[s]*D(data['prices'][s][day]['close']) for s in symbols)
        claims=sum((D(r['amount']) for r in receivables.values()),D(0))
        nav=cash+market+claims
        assert cash>=0 and all(q>=0 for q in positions.values()) and nav>0
        row={'date':day,'nav':str(nav),'cash':str(cash),'market_value':str(market),
             'receivables':{k:dict(v) for k,v in receivables.items()},'positions':dict(positions),
             'gross':str(market/nav),'last_event_hash':last_hash}
        curve.append(row);prior=day;prior_nav=nav
    return {'events':events,'curve':curve,'orders':orders,'last_hash':last_hash,'mode':'OFFLINE_RESEARCH_ONLY',
            'native_engine_parity_verified':False,'orders_enabled':False}
