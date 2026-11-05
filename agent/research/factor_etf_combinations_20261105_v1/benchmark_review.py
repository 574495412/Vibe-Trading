"""Complete broad-market baselines without changing any candidate targets."""
from datetime import datetime, timezone
from decimal import localcontext
from pathlib import Path
import math
import numpy as np
from .run import HERE,read,save,sha,clocks,metrics
from .account import simulate
from .verify import verify_account


def main():
    out=HERE/'execution';data=read(HERE/'data.json');formation=read(out/'formation.json')
    registration={'registered_at_utc':datetime.now(timezone.utc).isoformat(),
        'reason':'Complete SPY/QQQ reinvestment opportunity-cost references after original results. No candidate changes.',
        'controls':['SPY_monthly','QQQ_monthly'],'reference_definitions':['SPY/QQQ gross ex-date fractional reinvestment','SPY/QQQ30pct-haircut ex-date fractional reinvestment'],
        'reference_numbers_preliminarily_inspected':True,'candidate_reoptimization':False,'orders_enabled':False,
        'sources':{str(p):sha(p) for p in [Path(__file__),HERE/'account.py',HERE/'verify.py',HERE/'data.json',out/'formation.json']}}
    save(HERE/'benchmark_review_registration.json',registration)
    for row in formation.values():row['weights'].update({'SPY_monthly':{'SPY':1.},'QQQ_monthly':{'QQQ':1.}})
    save(out/'benchmark_formation.json',formation)
    days,settles,pays=clocks(data);clock=read(out/'clocks.json');accounts=[];audits=[]
    for cost,settings in read(HERE/'protocol.json')['costs'].items():
        for name in registration['controls']:
            label=cost+'__'+name;folder=out/label;folder.mkdir(exist_ok=False)
            ledger=simulate(name,settings,data,formation,days,settles,pays)
            summary={'name':name,'cost':cost,**metrics(ledger),'orders_enabled':False,'independent_oos_verified':False}
            save(folder/'account.json',ledger);save(folder/'summary.json',summary)
            with localcontext() as ctx:
                ctx.prec=40;audit=verify_account(label,data,formation,clock)
            save(folder/'verification.json',audit);accounts.append(summary);audits.append(audit)
    reference_curves={};references={}
    for symbol in ['SPY','QQQ']:
        for haircut in [0,.3]:
            nav=1e5;previous=None;curve=[]
            for day in days:
                row=data['prices'][symbol][day];close=float(row['close'])
                dividend=float(data['dividends'][symbol].get(day,{}).get('amount',0))*(1-haircut)
                nav*=close/float(row['open']) if previous is None else (close+dividend)/previous
                curve.append({'date':day,'nav':nav,'gross':1.});previous=close
            key=f'{symbol}_'+('gross' if not haircut else 'net30')+'_fractional_exdate_reinvestment'
            reference_curves[key]=curve
            references[key]=metrics({'curve':[dict(r,receivables={}) for r in curve],'events':[],'orders':[]})
    n=len(days);rng=np.random.default_rng(20261105)
    starts=rng.integers(0,n,size=(2000,math.ceil(n/21)));ix=((starts[...,None]+np.arange(21))%n).reshape(2000,-1)[:,:n]
    allrefs={s['cost']+'__'+s['name']:read(out/(s['cost']+'__'+s['name'])/'account.json')['curve'] for s in accounts}
    comparisons={}
    for cost in ['base','double']:
        candidate=read(out/(cost+'__quality_momentum')/'account.json')['curve'];a=np.array([1e5]+[float(x['nav']) for x in candidate])
        comparisons[cost]={}
        for name,curve in dict(reference_curves,**{k:v for k,v in allrefs.items() if k.startswith(cost)}).items():
            b=np.array([1e5]+[float(x['nav']) for x in curve]);excess=np.diff(np.log(a))-np.diff(np.log(b));draws=excess[ix].mean(axis=1)*252
            comparisons[cost][name]={'return_difference':float((a[-1]-b[-1])/1e5),
                'annualized_log_excess':float(excess.mean()*252),'four_candidate_bonferroni_lower':float(np.quantile(draws,.05/4))}
    result={'status':'COMPLETE_NO_FULL_GROSS_BENCHMARK_OUTPERFORMANCE','completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'account_controls':accounts,'audits':audits,'idealized_references':references,'quality_momentum_comparisons':comparisons,
        'meaning':'SPY is investable S&P500 proxy, not official index. Fractional reinvestment at ex-date ignores payment lag and execution costs; gross reference has no investor tax. It is an opportunity-cost reference, not an executed account.',
        'original_candidate_results_unchanged':True,'orders_enabled':False}
    save(HERE/'benchmark_review.json',result);save(HERE/'benchmark_reference_curves.json',reference_curves)
    print({k:{x:v[x] for x in ['return','cagr','max_close_drawdown']} for k,v in references.items()})
    print([{k:a[k] for k in ['name','cost','return','cagr','max_close_drawdown']} for a in accounts])


if __name__=='__main__':main()
