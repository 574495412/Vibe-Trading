"""Independent native reconstruction of the repaired QQQ controls."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D, ROUND_FLOOR
from fractions import Fraction
from pathlib import Path
import json
import math
import time
import numpy as np
import pandas as pd
from .formation import HERE, load_inputs
from ..factor_combinations_20261105_v1.replay_adapter import ReplayLedger
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def check(condition, message):
    if not condition: raise ValueError(message)


def verify_account(job):
    cost,name=job; folder=HERE/'execution_qqq_repair_v2'/(cost+'__'+name); deadline=time.monotonic()+7200
    while not (folder/'summary.json').exists():
        if (folder/'failure.json').exists(): raise ValueError('Execution failed: '+str(folder))
        if time.monotonic()>deadline: raise TimeoutError('Account completion exceeded')
        time.sleep(5)
    record=h.read(folder/'events_and_snapshot.json'); events=record['events']; snap=record['snapshot']
    curve=h.read(folder/'daily_curve.json'); summary=h.read(folder/'summary.json'); decisions=h.read(HERE/'formation/decisions.json')
    protocol=h.read(HERE/'protocol.json'); _,prices,_,actions=load_inputs(); cal=h.calendar()
    for k,v in protocol['costs'][cost].items(): check(snap['policy'][k]==v,'Costs changed')
    check(snap['policy']['orders_enabled'] is False,'Orders flag changed')
    restored=ReplayLedger.restore(snap['policy'],events,snap)
    audit=h.audit_prices_and_chain(snap['policy'],events,snap,curve,prices)
    check(len(curve)==939,'Daily coverage differs')
    nav=np.array([100000.]+[float(r['nav']) for r in curve])
    for k,v in {'return':nav[-1]/nav[0]-1,'max_close_drawdown':max(1-nav/np.maximum.accumulate(nav))}.items():
        check(abs(v-float(summary['net_nav'][k]))<1e-12,'Summary arithmetic differs')
    targets={e['decision_session']:e for e in events if e['kind']=='target'}
    check(set(targets)==set(decisions),'Target sessions differ')
    for day,e in targets.items():
        check(e['weights']==decisions[day]['allocations'][name]['weights'],'Target allocation changed')
        check(pd.Timestamp(e['signal_at'])<pd.Timestamp(e['known_at'])<pd.Timestamp(e['execute_at']),'Causal target violation')
        next_day=cal.index[cal.index.get_loc(pd.Timestamp(day))+1]
        check(pd.Timestamp(e['execute_at'])==cal.loc[next_day,'open'],'Execution not next open')
        check(h.read(Path(e['source_path']))['decision']==decisions[day],'Source target changed')
    entitlements={e['id']:e for e in events if e['kind']=='dividend_entitlement'}; paid=set()
    for e in events:
        if e['kind']=='dividend_entitlement':
            day=str(pd.Timestamp(e['entitlement_at']).date()); issuer=actions[e['symbol']][day]
            check(D(e['net_per_share'])==D(issuer['amount'])*D('.7'),'Dividend tax or issuer amount differs')
            check(pd.Timestamp(e['entitlement_at'])==cal.loc[pd.Timestamp(day),'open'],'Dividend ex boundary differs')
        elif e['kind']=='dividend_payment':
            original=entitlements[e['entitlement_id']]; s=original['symbol']; ex=str(pd.Timestamp(original['entitlement_at']).date())
            issuer=actions[s][ex]; due=cal.index[cal.index>=pd.Timestamp(issuer['pay_date'])][0]
            check(pd.Timestamp(e['known_at'])==cal.loc[due,'close']+pd.Timedelta(minutes=5),'Dividend cash timing differs')
            check(e['issuer_record']=={'symbol':s,**issuer},'Issuer source mismatch')
            check(D(e['amount'])==D(original['eligible_quantity'])*D(original['net_per_share']),'Dividend amount differs')
            check(e['entitlement_id'] not in paid,'Duplicate payment'); paid.add(e['entitlement_id'])
    expected_paid={eid for eid,e in entitlements.items() if actions[e['symbol']][str(pd.Timestamp(e['entitlement_at']).date())]['pay_date']<=h.LAST}
    check(paid==expected_paid,'Missing or premature payments')
    if name=='quality_only':
        old=h.read(HERE.parent/'factor_combinations_20261105_v1/execution'/(cost+'__quality_only')/'daily_curve.json')
        for new,prior in zip(curve,old):
            for k,v in prior.items():
                check(({s:q for s,q in new[k].items() if s!='QQQ'} if k=='positions' else new[k])==v,'Original quality daily parity differs')
    result={'account':folder.name,'status':'PASS','restored_events':len(events),'daily_navs':len(curve),'fills':len(snap['fills']),
        'dividend_entitlements':len(entitlements),'dividend_payments':len(paid),'independent_arithmetic':audit['arithmetic_audit'],
        'prior_quality_curve_exact_parity':name=='quality_only','verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'artifacts':{p.name:h.sha(p) for p in folder.glob('*.json')},'verifier_sha256':h.sha(Path(__file__))}
    immutable_json(folder/'persisted_verification.json',result)
    return result


def run():
    protocol=h.read(HERE/'protocol.json');out=HERE/'execution_qqq_repair_v2'
    seal=h.read(out/'implementation_seal.json')
    check(h.sha(HERE/'run_repair_v2.py')==seal['code_sha256'],'Repair code changed')
    results=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for result in pool.map(verify_account,[(c,'qqq_full_monthly') for c in protocol['costs']]):
            results.append(result);print(json.dumps({'verified_repair':result['account']}),flush=True)
    immutable_json(out/'verification.json',{'status':'PASS_WITH_DECLARED_LIMITS','accounts':results,
        'verifier_sha256':h.sha(Path(__file__)),'orders_enabled':False})


if __name__=='__main__': run()
