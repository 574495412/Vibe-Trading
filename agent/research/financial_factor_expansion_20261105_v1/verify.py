"""Independent scalar reconstruction of facts, signals, targets and native accounts."""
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


def verify_factors():
    coverage = h.read(HERE/'coverage.json'); saved = h.read(HERE/'formation/decisions.json')
    protocol = h.read(HERE/'protocol.json'); policy = h.read(h.HERE/'policy.json')
    sources = {m['symbol']:h.read(h.DATA/'raw'/('CIK'+m['cik']+'-facts.json'))['facts']['us-gaap'] for m in policy['members']}
    cells = 0; values_checked = 0; max_error = 0.; correlations = []
    for day, decision in saved.items():
        raw = {}; rows = coverage['cells'][day]; symbols = sorted(rows)
        for s, row in rows.items():
            if not row['eligible'] or row['common_status']!='AVAILABLE': continue
            f = row['prior_quality_state']; fields = row['fields']; current = datetime.fromisoformat(f['annual_start'])
            check(pd.Timestamp(f['filing_available_at_utc'])<=pd.Timestamp(decision['asof']),'Future filing')
            for name, selected in fields.items():
                if name=='capex_diagnostic': continue
                expected = set()
                for fact in sources[s][selected['tag']]['units']['USD']:
                    if fact.get('accn')!=f['accession'] or fact.get('end')!=selected['end']: continue
                    start = fact.get('start')
                    if name in ('assets','previous_assets'):
                        if start is not None: continue
                    else:
                        if not start or not 330 <= (datetime.fromisoformat(fact['end'])-datetime.fromisoformat(start)).days+1 <=400: continue
                        if name!='previous_cfo' and start!=f['annual_start']: continue
                    val = D(str(fact['val']))
                    if val.is_finite(): expected.add((start,val))
                check(expected=={(selected['start'],D(selected['value']))},'Source USD fact differs')
                if name.startswith('previous_'):
                    check(datetime.fromisoformat(selected['end'])+timedelta(days=1)==current,'Comparatives not contiguous')
                values_checked += 1
            a, previous, c, pc, income = (D(fields[k]['value']) for k in ('assets','previous_assets','cfo','previous_cfo','income'))
            check(a>0 and previous>0,'Nonpositive asset denominator')
            raw[s] = {'Q':float((c+income-abs(c-income))/(2*a)), 'I':float(1-a/previous), 'C':float((c-pc)/a)}
        check(sorted(raw)==decision['common_known'],'Common mask differs')
        expected_scores = {s:dict(v) for s,v in raw.items()}
        for factor in ('I','C'):
            vals = [v[factor] for v in raw.values()]; mean = sum(vals)/len(vals)
            std = math.sqrt(sum((v-mean)**2 for v in vals)/(len(vals)-1))
            for s,v in raw.items(): expected_scores[s][factor]=(v[factor]-mean)/std
        ranks = {}
        for factor in ('Q','I','C'):
            ranks[factor] = {s:Fraction(1+sum(v[factor]<row[factor] for v in raw.values())+sum(v[factor]<=row[factor] for v in raw.values()),2*len(raw)) for s,row in raw.items()}
            check({s:str(v) for s,v in ranks[factor].items()}==decision['percentile_ranks'][factor],'Rank differs')
        for s,scores in expected_scores.items():
            for k,v in scores.items():
                error=abs(v-decision['library_scores'][s][k]); max_error=max(max_error,error)
                check(error<1e-10,'Library formula differs'); cells+=1
        def target(scores):
            ranking=sorted(scores,key=lambda s:(-scores[s],s)); selected=ranking[:5] if len(scores)>=5 else []
            weights={s:D('.032') if s in decision['eligible'] else D(0) for s in symbols}
            for s in selected: weights[s]+=D('.48')*len(scores)/50
            return selected,weights
        expected={}
        families=protocol['candidates']|{'quality_only':['Q'],'investment_only':['I'],'cashflow_improvement_only':['C']}
        for name,components in families.items():
            blend={s:sum(ranks[k][s] for k in components)/len(components) for s in raw}
            selected,w=target(blend); expected[name]=w
            check(selected==decision['allocations'][name]['selected'],'Selection differs')
        gross=sum(expected['quality_only'].values()); each=(gross/len(decision['eligible'])).quantize(D('1e-18'),rounding=ROUND_FLOOR)
        expected['universe_equal_weight']={s:each if s in decision['eligible'] else D(0) for s in symbols}
        for w in expected.values(): w.update(SPY=D(0),QQQ=D(0))
        for name,symbol,weight in [('spy_matched_gross','SPY',gross),('spy_full_monthly','SPY',D(1)),('qqq_full_monthly','QQQ',D(1))]:
            expected[name]=dict.fromkeys(symbols+['SPY','QQQ'],D(0)); expected[name][symbol]=weight
        for name,w in expected.items(): check(w=={s:D(v) for s,v in decision['allocations'][name]['weights'].items()},'Target differs')
        correlations.append(pd.DataFrame(raw).T.corr(method='spearman'))
    result={'status':'PASS','factor_cells':cells,'source_values_checked':values_checked,'decisions':len(saved),
        'max_absolute_formula_error':max_error,'mean_within_decision_rank_correlation':(sum(correlations)/len(correlations)).to_dict(),
        'verifier_sha256':h.sha(Path(__file__)),'orders_enabled':False}
    immutable_json(HERE/'factor_verification.json',result); print(json.dumps(result),flush=True)


def verify_account(job):
    cost,name=job; folder=HERE/'execution'/(cost+'__'+name); deadline=time.monotonic()+7200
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
    if not (HERE/'factor_verification.json').exists(): verify_factors()
    formation=h.read(HERE/'formation/seal.json'); implementation=h.read(HERE/'execution/implementation_seal.json')
    sources=formation['sources']|formation['code']|implementation['code']
    for path,digest in sources.items(): check(h.sha(path)==digest,'Frozen source changed: '+path)
    protocol=h.read(HERE/'protocol.json'); jobs=[(c,n) for c in protocol['costs'] for n in list(protocol['candidates'])+protocol['controls']]
    results=[]; failures=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures={pool.submit(verify_account,j):j for j in jobs}
        for f in as_completed(futures):
            try:
                result=f.result();results.append(result);print(json.dumps({'verified':result['account'],'done':len(results),'total':len(jobs)}),flush=True)
            except Exception as error:
                failures.append({'job':futures[f],'error':f'{type(error).__name__}: {error}'});print(json.dumps(failures[-1]),flush=True)
    for path,digest in sources.items(): check(h.sha(path)==digest,'Source changed during verification')
    result={'status':'PASS_WITH_DECLARED_LIMITS' if len(results)==20 and not failures else 'FAIL','accounts':results,
        'failures':failures,'verified_source_files':len(sources),'completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'orders_enabled':False,'independent_oos_verified':False}
    immutable_json(HERE/'execution/verification.json',result)
    if failures: raise RuntimeError('Audit failures retained')


if __name__=='__main__':
    run()
