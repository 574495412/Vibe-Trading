"""Independent source and cash-flow reconciliation of the offline model."""
from collections import defaultdict
from decimal import Decimal, localcontext
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from .run import HERE, read, sha, save, calendar

D=lambda x:Decimal(str(x))


def check(value,message):
    if not value:raise AssertionError(message)


def verify_account(label, data, formation, clock):
    folder=HERE/'execution'/label;account=read(folder/'account.json');summary=read(folder/'summary.json')
    cost=read(HERE/'protocol.json')['costs'][summary['cost']]
    rate=D(cost['fee_bps'])/10000;slip=D(cost['slippage_bps'])/10000;minimum=D(cost['minimum_fee'])
    events=account['events'];byday=defaultdict(list);oldhash='0'*64
    for e in events:
        body={k:v for k,v in e.items() if k!='hash'}
        oldhash=hashlib.sha256((oldhash+'\n'+json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False)).encode()).hexdigest()
        check(oldhash==e['hash'],'Event hash chain')
        byday[e['day']].append(e)
    check(oldhash==account['last_hash'],'Terminal hash')
    orders=defaultdict(list)
    for o in account['orders']:orders[o['day']].append(o)
    symbols=sorted(data['prices']);positions={s:0 for s in symbols};cash=D(100000);claims={};before_nav=D(100000)
    prior='2014-12-31';maxerr=D(0);totalfees=D(0);fills=0;zero_volume_orders=0
    for row in account['curve']:
        day=row['date'];start_positions=dict(positions)
        intent={s:int(D(formation[prior]['weights'][summary['name']].get(s,0))*before_nav/D(data['prices'][s][prior]['close']))
                for s in symbols} if prior in formation and (not summary['name'].endswith('_buyhold') or prior=='2014-12-31') else None
        planned={o['symbol']:o for o in orders[day]}
        if intent is None:check(not planned,'Unexpected target')
        else:
            check(set(planned)=={s for s in symbols if intent[s]!=positions[s]},'All requested orders present')
            for s,o in planned.items():
                check(o['desired']==intent[s] and o['requested']==abs(intent[s]-positions[s]),'Prior-close shares')
                check(o['decision_day']==prior and D(o['prior_nav'])==before_nav,'Decision timing')
                check(o['side']==(1 if intent[s]>positions[s] else -1),'Trade side')
                cap=int(D(data['prices'][s][prior]['volume'])*D('.001')) if D(data['prices'][s][day]['volume'])>0 else 0
                check(cap==o['capacity'] and 0<=o['filled']<=min(cap,o['requested']),'Capacity constraint')
                check(o['expired']==o['requested']-o['filled'],'Day expiry accounting')
                if not cap:zero_volume_orders+=1
        seen_div=set();seen_fill=set()
        for e in byday[day]:
            if e['kind']=='dividend':
                s=e['symbol'];a=data['dividends'][s][day];amount=D(a['amount'])*D('.7')*start_positions[s]
                check(e['quantity']==start_positions[s] and D(e['amount'])==amount,'Ex-date opening ownership')
                check(e['due']==clock['payments'][s+':'+day],'Issuer payment date')
                check(e['id'] not in claims,'Duplicate claim')
                claims[e['id']]={'amount':amount,'due':e['due'],'kind':'dividend'};seen_div.add(s)
            elif e['kind']=='fill':
                s=e['symbol'];o=planned[s];q=e['quantity'];side=e['side'];seen_fill.add(s)
                price=D(data['prices'][s][day]['open'])*(1+side*slip)
                check(D(e['price'])==price and q==o['filled'] and side==o['side'],'Fill vs source and intent')
                fee=max(minimum,q*price*rate);check(D(e['fee'])==fee,'Fee formula')
                check(D(e['slippage'])==q*D(data['prices'][s][day]['open'])*slip,'Slippage formula')
                # Independent binary search for maximum cash-feasible quantity.
                low,high=0,min(o['requested'],o['capacity'])
                while low<high:
                    mid=(low+high+1)//2;charge=max(minimum,mid*price*rate)+(mid*price if side==1 else 0)
                    if charge<=cash:low=mid
                    else:high=mid-1
                check(q==low,'Fill must be maximum quantity under cash/volume model')
                cash-=fee;totalfees+=fee;fills+=1;positions[s]+=side*q
                if side==1:cash-=q*price
                else:
                    check(e['due']==clock['settlements'][day],'Settlement lag')
                    claims[s+':sale:'+day]={'amount':q*price,'due':e['due'],'kind':'sale'}
            elif e['kind']=='release':
                r=claims.pop(e['id']);check(D(e['amount'])==r['amount'],'Release amount')
                check(r['due']<day if e['phase']=='open' else r['due']<=day,'No premature cash')
                cash+=r['amount']
            else:raise AssertionError('Unknown event')
            check(cash>=0 and all(v>=0 for v in positions.values()),'No borrowing or shorts')
        check(seen_div=={s for s in symbols if day in data['dividends'][s]},'All dividends recorded')
        check(seen_fill=={s for s,o in planned.items() if o['filled']},'All fills recorded')
        # Zero-filled orders must have no affordable unit or no capacity; cash
        # after fills is conservative for this check; full intent remains saved.
        check(not any(r['due']<=day for r in claims.values() if r['due'] is not None),'Matured receivable not released')
        nav=cash+sum(positions[s]*D(data['prices'][s][day]['close']) for s in symbols)+sum((r['amount'] for r in claims.values()),D(0))
        err=abs(nav-D(row['nav']));maxerr=max(maxerr,err)
        check(err<D('1e-20') and abs(cash-D(row['cash']))<D('1e-20'),'Daily NAV/cash reconciliation')
        check(positions==row['positions'],'Position reconciliation')
        check(set(claims)==set(row['receivables']),'Receivable keys')
        for k,r in claims.items():check(str(r['amount'])==row['receivables'][k]['amount'] and r['due']==row['receivables'][k]['due'],'Receivable details')
        prior=day;before_nav=nav
    nav=np.array([100000.]+[float(r['nav']) for r in account['curve']]);dd=1-nav/np.maximum.accumulate(nav)
    check(abs(summary['return']-(nav[-1]/1e5-1))<1e-12,'Summary return')
    check(abs(summary['max_close_drawdown']-dd.max())<1e-12,'Summary drawdown')
    return {'account':label,'status':'PASS','events':len(events),'daily_navs':len(account['curve']),
        'fills':fills,'fees':str(totalfees),'max_nav_error':str(maxerr),'zero_capacity_orders':zero_volume_orders,
        'files':{str(p):sha(p) for p in [folder/'account.json',folder/'summary.json']}}


def verify_features(data,formation):
    symbols=['QUAL','MTUM','USMV','VLUE'];dates=[str(d.date()) for d in calendar().loc['2013-01-01':'2026-09-30'].index]
    series={};checked=0;maxerr=0
    for s in symbols:
        out=[];prev=None;level=1.
        for d in dates:
            row=data['prices'][s].get(d)
            if row is None:out.append(float('nan'));continue
            close=float(row['close'])
            if prev is not None:level*= (close+float(data['dividends'][s].get(d,{}).get('amount',0)))/prev
            out.append(level);prev=close
        series[s]=np.array(out)
    for date,row in formation.items():
        i=dates.index(date);vals={}
        for s in symbols:
            a=series[s];window=a[i-63:i+1];ret=window[1:]/window[:-1]-1
            v={'m12':a[i-21]/a[i-252]-1,'m6':a[i-21]/a[i-126]-1,
               'vol':float(np.sqrt(np.sum((ret-ret.mean())**2)/62)), 'trend':a[i]/np.mean(a[i-199:i+1])-1}
            vals[s]=v
            for k,x in v.items():
                err=abs(x-row['features'][k][s]);maxerr=max(maxerr,err);check(err<1e-10,'Scalar feature disagreement');checked+=1
        rank=lambda s,k:(sum(vals[x][k]<vals[s][k] for x in symbols)+(sum(vals[x][k]==vals[s][k] for x in symbols)+1)/2)/4
        ranking=sorted(symbols,key=lambda s:(-(rank(s,'m12')+rank(s,'m6')),s));check(ranking==row['ranking'],'Independent ranking')
        inv={s:1/vals[s]['vol'] for s in symbols};total=sum(inv.values())
        expected={'quality_momentum':{'QUAL':.5,'MTUM':.5},'equal_four':{s:.25 for s in symbols},
                  'inverse_vol_four':{s:v/total for s,v in inv.items()},'relative_momentum_two':{s:.5 for s in ranking[:2]},
                  'absolute_relative_momentum_two':{s:.5 for s in ranking[:2] if vals[s]['trend']>0}}
        expected.update({s+'_buyhold':{s:1.} for s in symbols+['SPY','QQQ']})
        for name,weights in expected.items():
            got=row['weights'][name];check(set(weights)==set(got),'Target member equality')
            check(all(abs(v-got[s])<1e-10 for s,v in weights.items()),'Target weight equality')
    return {'status':'PASS','scalar_cells':checked,'max_absolute_error':maxerr,'decision_count':len(formation)}


def main():
    out=HERE/'execution';seal=read(out/'implementation_seal.json')
    for p,d in seal['sources'].items():check(sha(p)==d,'Sealed source changed')
    data=read(HERE/'data.json');formation=read(out/'formation.json');clock=read(out/'clocks.json')
    features=verify_features(data,formation);results=[]
    with localcontext() as context:
        context.prec=40
        for s in read(out/'summary.json')['accounts']:
            results.append(verify_account(s['cost']+'__'+s['name'],data,formation,clock))
    save(out/'verification.json',{'status':'PASS_WITH_DECLARED_LIMITS','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'features':features,'accounts':results,'verifier_sha256':sha(Path(__file__)),'orders_enabled':False,
        'native_engine_parity_verified':False,'independent_oos_verified':False})
    print(json.dumps({'status':'PASS_WITH_DECLARED_LIMITS','accounts':len(results),'features':features,
        'daily_navs':sum(r['daily_navs'] for r in results),'fills':sum(r['fills'] for r in results)}))


if __name__=='__main__':main()
