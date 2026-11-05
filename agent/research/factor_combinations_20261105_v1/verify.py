"""Independent scalar factor reconstruction and saved-account verification."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
from decimal import Decimal as D,ROUND_FLOOR
from fractions import Fraction
from pathlib import Path
import json
import time
import numpy as np
import pandas as pd

from .formation import HERE,PRIOR,load_inputs
from .replay_adapter import ReplayLedger
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def check(test,message):
    if not test:raise ValueError(message)


def scalar_prices(series,benchmark,location):
    p=series.to_numpy(dtype=float);b=benchmark.to_numpy(dtype=float);t=location
    r=p[1:]/p[:-1]-1; rb=b[1:]/b[:-1]-1
    result={k:float('nan') for k in ['M','R','D','T']}
    if t>=252 and np.isfinite(p[t-252:t+1]).all():result['M']=p[t-21]/p[t-252]-1
    rr=r[t-63:t]
    if len(rr)==63 and np.isfinite(rr).all():result['D']=-float(np.sqrt(sum(min(x,0)**2 for x in rr)/63))
    y=p[t-125:t+1]
    if len(y)==126 and np.isfinite(y).all() and (y>0).all():
        y=np.log(y);x=np.arange(126,dtype=float)
        slope,intercept=np.linalg.lstsq(np.column_stack([x,np.ones(126)]),y,rcond=None)[0]
        total=((y-y.mean())**2).sum()
        if total>0:result['T']=float(np.sign(slope)*max(0.,min(1.,1-((y-(slope*x+intercept))**2).sum()/total)))
    residual=[]
    for j in range(t-62,t+1):
        # r[j-1] is the return at price row j; beta excludes that return.
        a=r[j-127:j-1];m=rb[j-127:j-1]
        if len(a)!=126 or not np.isfinite(a).all() or not np.isfinite(m).all() or not np.isfinite(r[j-1]):break
        variance=np.sum((m-m.mean())**2)
        if variance<=0:break
        beta=np.sum((a-a.mean())*(m-m.mean()))/variance
        residual.append(r[j-1]-beta*rb[j-1])
    if len(residual)==63 and np.std(residual,ddof=1)>0:result['R']=float(sum(residual)/np.std(residual,ddof=1))
    return result


def reference_targets(symbols,eligible,scores):
    ranking=sorted(scores,key=lambda s:(-scores[s],s));selected=ranking[:5] if len(scores)>=5 else []
    weights={s:D('.032') if s in eligible else D(0) for s in symbols}
    for s in selected:weights[s]+=D('.48')*len(scores)/50
    return selected,weights


def verify_factors():
    protocol=h.read(HERE/'protocol.json'); saved=h.read(HERE/'formation/decisions.json')
    prior=h.read(PRIOR/'results/decisions.json')
    policy,_,_,close,benchmark,_,_=load_inputs();symbols=[m['symbol'] for m in policy['members']]
    errors={k:0. for k in ['Q','M','R','D','T']};count=0;rank_correlations=[]
    for day,dec in saved.items():
        loc=close.index.get_loc(pd.Timestamp(day,tz='UTC'));values={};states=prior[day]['new']['states']
        eligible=[s for s in symbols if states[s]['eligible_for_reference_weights']]
        check(set(eligible)==set(dec['eligible']),'Eligibility changed')
        for s in symbols:
            row=scalar_prices(close[s],benchmark,loc);f=states[s]['fundamental']
            if f['status']=='AVAILABLE':
                v=f['facts_usd'];a,b,c=D(v['cfo']),D(v['income']),D(v['assets'])
                row['Q']=float((a+b-abs(a-b))/(2*c))
                check(pd.Timestamp(f['filing_available_at_utc'])<=pd.Timestamp(dec['asof']),'Future filing')
            else:row['Q']=float('nan')
            if s in eligible and all(np.isfinite(v) for v in row.values()):values[s]=row
        check(set(values)==set(dec['common_known']),'Common-known mask differs')
        for s,row in values.items():
            for k,v in row.items():
                difference=abs(v-dec['raw_factors'][s][k]);errors[k]=max(errors[k],difference)
                check(difference<1e-8*max(1,abs(v)),f'Scalar factor differs: {day}/{s}/{k}')
                count+=1
        ranks={}
        for k in errors:
            ranks[k]={s:Fraction(sum(w[k]<v[k] for w in values.values())+1+sum(w[k]<=v[k] for w in values.values()),2*len(values)) for s,v in values.items()}
            check({s:str(v) for s,v in ranks[k].items()}==dec['percentile_ranks'][k],'Rank/tie differs')
        expected={}
        for name,components in protocol['candidates'].items():
            if name=='quality_momentum_sleeves':continue
            blend={s:sum(ranks[k][s] for k in components)/len(components) for s in values}
            selected,w=reference_targets(symbols,eligible,blend)
            check(selected==dec['allocations'][name]['selected'],'Composite selection differs')
            expected[name]=w
        for name,k in [('quality_only','Q'),('momentum_only','M')]:
            selected,w=reference_targets(symbols,eligible,ranks[k]);expected[name]=w
            check(selected==dec['allocations'][name]['selected'],'Single factor selection differs')
        expected['quality_momentum_sleeves']={s:(expected['quality_only'][s]+expected['momentum_only'][s])/2 for s in symbols}
        gross=sum(expected['quality_only'].values());each=(gross/len(eligible)).quantize(D('1e-18'),rounding=ROUND_FLOOR)
        expected['universe_equal_weight']={s:each if s in eligible else D(0) for s in symbols}
        for w in expected.values():w['SPY']=D(0)
        expected['spy_matched_gross']={**dict.fromkeys(symbols,D(0)),'SPY':gross}
        expected['spy_buy_hold_full']={**dict.fromkeys(symbols,D(0)),'SPY':D(1)}
        for name,w in expected.items():
            check(w=={s:D(v) for s,v in dec['allocations'][name]['weights'].items()},'Target weight differs: '+name)
        matrix=pd.DataFrame({k:{s:float(v) for s,v in r.items()} for k,r in ranks.items()}).corr()
        rank_correlations.append(matrix)
    mean=sum(rank_correlations)/len(rank_correlations)
    result={'status':'PASS','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'scalar_factor_cells':count,'decisions':len(saved),'max_absolute_errors':errors,
        'within_decision_rank_correlation_mean':mean.to_dict(),'target_families':11,
        'unknown_and_retired_members_not_filled':True,'source_sha256':h.sha(Path(__file__)),
        'decisions_sha256':h.sha(HERE/'formation/decisions.json'),'orders_enabled':False}
    immutable_json(HERE/'factor_verification.json',result)
    print(json.dumps({'factor_verification':'PASS','cells':count,'errors':errors}),flush=True)


def await_account(folder):
    deadline=time.monotonic()+7200
    while not (folder/'summary.json').exists():
        if (folder/'failure.json').exists():raise ValueError('Account execution failed: '+str(folder))
        if time.monotonic()>deadline:raise TimeoutError('Account completion wait exceeded')
        time.sleep(5)


def verify_account(job):
    cost,name=job;folder=HERE/'execution'/(cost+'__'+name);await_account(folder)
    saved=h.read(folder/'events_and_snapshot.json');snap=saved['snapshot'];events=saved['events']
    curve=h.read(folder/'daily_curve.json');summary=h.read(folder/'summary.json')
    protocol=h.read(HERE/'protocol.json');decisions=h.read(HERE/'formation/decisions.json')
    _,prices,_,_,_,_,_=load_inputs()
    check(snap['policy']['orders_enabled'] is False,'Real orders flag')
    for k,v in protocol['costs'][cost].items():check(snap['policy'][k]==v,'Cost model mismatch')
    restored=ReplayLedger.restore(snap['policy'],events,snap)
    audit=h.audit_prices_and_chain(snap['policy'],events,snap,curve,prices)
    values=np.array([100000.]+[float(r['nav']) for r in curve])
    calculated={'return':values[-1]/100000-1,'max_close_drawdown':float((1-values/np.maximum.accumulate(values)).max())}
    for k,v in calculated.items():check(abs(v-float(summary['net_nav'][k]))<1e-12,'Summary metric mismatch')
    check(len(curve)==939 and len(snap['fills'])==summary['fills'],'Coverage/count mismatch')
    targets={e['decision_session']:e for e in events if e['kind']=='target'}
    check(set(targets)==({h.FIRST} if name=='spy_buy_hold_full' else set(decisions)),'Target dates differ')
    for day,e in targets.items():
        check(e['weights']==decisions[day]['allocations'][name]['weights'],'Ledger target differs')
        next_day=h.calendar().index[h.calendar().index.get_loc(pd.Timestamp(day))+1]
        check(pd.Timestamp(e['signal_at'])<pd.Timestamp(e['known_at'])<pd.Timestamp(e['execute_at']),'Target clock violation')
        check(pd.Timestamp(e['execute_at'])==h.calendar().loc[next_day,'open'],'Next-open mismatch')
        check(h.read(Path(e['source_path']))['decision']==decisions[day],'Source formation mismatch')
    contribution={s:D(0) for s in snap['positions']}
    for e in events:
        if e['kind']=='fill':
            req=snap['orders'][e['order_id']]['request'];value=D(e['quantity'])*D(e['price'])
            fee=max(D(snap['policy']['minimum_fee']),value*D(snap['policy']['fee_bps'])/10000)
            contribution[req['symbol']]+=(value if req['side']=='sell' else -value)-fee
        elif e['kind']=='dividend_entitlement':contribution[e['symbol']]+=D(e['eligible_quantity'])*D(e['net_per_share'])
        elif e['kind']=='cash_merger_entitlement':contribution[e['symbol']]+=D(e['eligible_quantity'])*D(e['gross_per_share'])
        check(e['kind'] not in ('dividend_payment','cash_merger_payment'),'Unverified payment imputed')
    for s,q in restored.positions.items():
        if q:contribution[s]+=q*restored.marks[s]
    check(contribution=={s:D(v) for s,v in summary['contribution'].items()},'Contribution mismatch')
    check(abs(sum(contribution.values())-(restored.equity()-D(100000)))<D('1e-19'),'Contributions do not reconcile')
    previous=D(100000)
    for year in ('2023','2024','2025','2026'):
        end=D([r for r in curve if r['date'].startswith(year)][-1]['nav'])
        check(end/previous-1==D(summary['annual_returns'][year]),'Calendar return differs');previous=end
    old_end=D([r for r in curve if r['date'].startswith('2024')][-1]['nav'])
    check(D(curve[-1]['nav'])/old_end-1==D(summary['continuous_recent_2025_2026_return']),'Recent period mismatch')
    quality_parity=None
    if name=='quality_only':
        prior=h.read(PRIOR/'results'/(cost+'__conservative_profitability')/'daily_curve.json')
        for row,old in zip(curve,prior):
            for k,v in old.items():
                if k=='positions':check({s:q for s,q in row[k].items() if s!='SPY'}==v,'Q positions differ')
                else:check(row[k]==v,'Q baseline daily fields differ: '+k)
        quality_parity=True
    if name=='spy_buy_hold_full' and cost=='base':
        reference=h.read(PRIOR/'sp500_review_20261105_v1/result.json')['SPY_costed_hold']
        check(abs(D(summary['net_nav']['return'])-D(reference['return']))<D('1e-20'),'SPY native differs from static reference')
    result={'account':folder.name,'status':'PASS','restored_events':len(events),'daily_navs':len(curve),
        'fills':len(snap['fills']),'independent_arithmetic':audit['arithmetic_audit'],
        'prior_quality_curve_exact_parity':quality_parity,
        'checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'artifacts':{p.name:h.sha(p) for p in folder.glob('*.json')},'verifier_sha256':h.sha(Path(__file__))}
    immutable_json(folder/'persisted_verification.json',result)
    return result


def run():
    verify_factors()
    protocol=h.read(HERE/'protocol.json');formation=h.read(HERE/'formation/seal.json');impl=h.read(HERE/'execution/implementation_seal.json')
    # Audit all frozen files before and after the complete family.
    sources=formation['sources']|formation['code']|impl['code']
    for path,expected in sources.items():check(h.sha(path)==expected,'Frozen file changed: '+path)
    jobs=[(c,n) for c in protocol['costs'] for n in list(protocol['candidates'])+protocol['controls']]
    results=[];failures=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        pending={pool.submit(verify_account,job):job for job in jobs}
        for f in as_completed(pending):
            try:
                row=f.result();results.append(row)
                print(json.dumps({'verified':row['account'],'done':len(results),'total':len(jobs)}),flush=True)
            except Exception as error:
                failures.append({'job':pending[f],'error':f'{type(error).__name__}: {error}'})
                print(json.dumps(failures[-1]),flush=True)
    for path,expected in sources.items():check(h.sha(path)==expected,'Frozen file changed during audit: '+path)
    result={'status':'PASS_WITH_DECLARED_LIMITS' if len(results)==22 and not failures else 'FAIL',
        'accounts':sorted(results,key=lambda x:x['account']),'failures':failures,
        'verified_source_files':len(sources),'verifier_sha256':h.sha(Path(__file__)),
        'completed_at_utc':datetime.now(timezone.utc).isoformat(),'orders_enabled':False,'independent_oos_verified':False}
    immutable_json(HERE/'execution/verification.json',result)
    if failures:raise RuntimeError('Verification failures retained')


if __name__=='__main__':run()
