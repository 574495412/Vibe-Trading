"""Execute the entire fixed combination family; no result-dependent branching."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime,timezone
from pathlib import Path
import json
import shutil
import time
import pandas as pd

from .formation import HERE,load_inputs
from .replay_adapter import ReplayLedger,build_plan
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json

D=h.D


def summarize(ledger,curve,audit,name,cost):
    snap=ledger.snapshot(); initial=D(snap['policy']['initial_cash'])
    contribution={s:D(0) for s in ledger.positions}
    turnover=D(0)
    for e in ledger.fills:
        order=snap['orders'][e['order_id']]['request'];value=D(e['quantity'])*D(e['price'])
        contribution[order['symbol']]+=(value if order['side']=='sell' else -value)-D(e['fee'])
        turnover+=value
    for e in ledger.events:
        if e['kind']=='dividend_entitlement':
            contribution[e['symbol']]+=D(e['eligible_quantity'])*D(e['net_per_share'])
        elif e['kind']=='cash_merger_entitlement':
            contribution[e['symbol']]+=D(e['eligible_quantity'])*D(e['gross_per_share'])
    for s,q in ledger.positions.items():
        if q:contribution[s]+=q*ledger.marks[s]
    if abs(sum(contribution.values())-(ledger.equity()-initial))>D('1e-19'):
        raise ValueError('Contribution does not sum to account profit')
    positives=sum((max(v,D(0)) for v in contribution.values()),D(0))
    years={};start=initial
    for year in ('2023','2024','2025','2026'):
        rows=[r for r in curve if r['date'].startswith(year)]
        years[year]=str(D(rows[-1]['nav'])/start-1);start=D(rows[-1]['nav'])
    early_end=D([r for r in curve if r['date'].startswith('2024')][-1]['nav'])
    return {'strategy':name,'cost':cost,'net_nav':h.metrics([r['nav'] for r in curve],initial),
        'net_less_exit_fee_reserve':h.metrics([r['nav_less_exit_fee_reserve'] for r in curve],initial),
        'annual_returns':years,'continuous_recent_2025_2026_return':str(D(curve[-1]['nav'])/early_end-1),
        'average_actual_gross':str(sum((D(r['gross_exposure']) for r in curve),D(0))/len(curve)),
        'peak_actual_gross':str(max(D(r['gross_exposure']) for r in curve)),
        'total_traded_notional':str(turnover),'turnover_to_initial_capital':str(turnover/initial),
        'fees':audit['total_fees'],'slippage':audit['modeled_slippage_usd'],
        'fills':len(snap['fills']),'orders':len(snap['orders']),
        'canceled_orders':sum(o['status']=='canceled' for o in snap['orders'].values()),
        'contribution':{s:str(v) for s,v in contribution.items()},
        'largest_positive_contribution_share':str(max(contribution.values())/positives) if positives else None,
        'end_cash':snap['cash'],'end_receivables':snap['receivables'],
        'merger_claim_full_haircut_fixed_trades':h.metrics([str(D(r['nav'])-D(r['receivables']['cash_merger_gross'])) for r in curve],initial),
        'independent_oos_verified':False,'orders_enabled':False,'production_eligible':False}


def execute_one(job):
    cost,name=job;started=time.monotonic();out=HERE/'execution';folder=out/(cost+'__'+name)
    folder.mkdir(exist_ok=False)
    try:
        protocol=h.read(HERE/'protocol.json');decisions=h.read(HERE/'formation/decisions.json')
        policy,prices,contract,_,_,_,_=load_inputs()
        native=h.read(h.CROSS/'validation_policy_v1.json')
        original=next(a for a in native['accounts'] if a['market']=='US')
        label=folder.name;cal=h.calendar();dates=cal.loc[h.FIRST:h.LAST].index
        first_bundle=h.read(out/'sources'/(h.FIRST+'.json'))
        acct={**original,**protocol['costs'][cost], 'id':label,'candidate':name,
            'symbols':list(prices),'created_at':first_bundle['known_at'],
            'mode':'research_validation_paper','orders_enabled':False,
            'max_target_gross':'1' if name=='spy_buy_hold_full' else '.8',
            'economic_admission':'NOT_PROMOTED','evidence_type':h.EVIDENCE,
            'actual_generated_at':h.read(out/'implementation_seal.json')['started_at_utc'],
            'cash_merger_contract':contract,'adapter_sha256':h.sha(h.HERE/'historical_merger_ledger.py'),
            'historical_recording_clock_is_simulated':True}
        ledger=ReplayLedger(acct)
        def seal(day):
            if name=='spy_buy_hold_full' and day!=h.FIRST:return
            date=pd.Timestamp(day);next_day=cal.index[cal.index.get_loc(date)+1]
            path=out/'sources'/(day+'.json');bundle=h.read(path)
            known=(pd.Timestamp(bundle['known_at'])+pd.Timedelta(minutes=1)).isoformat()
            ledger.apply({'id':label+':target:'+day,'kind':'target','known_at':known,
                'signal_at':cal.loc[date,'close'].isoformat(),'decision_session':day,
                'execute_at':cal.loc[next_day,'open'].isoformat(),'expires_at':cal.loc[next_day,'close'].isoformat(),
                'weights':decisions[day]['allocations'][name]['weights'],
                'marks':{s:prices[s].get(day,{}).get('close') for s in prices},
                'rules':{s:{'known_at':known,'valid_from':known,
                    'valid_until':(cal.loc[next_day,'close']+pd.Timedelta(seconds=1)).isoformat(),
                    'step':'1','min_qty':'1','min_notional':'0','historical_rule_certified':False,
                    'rule_meaning':'DECLARED_WHOLE_SHARE_MODEL'} for s in prices},
                'source_path':str(path),'source_sha256':h.sha(path),
                'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})
        seal(h.FIRST);curve=[]
        for date in dates[1:]:
            day=str(date.date());path=out/'sources'/(day+'.json');bundle=h.read(path)
            bundle.update(path=str(path),source_sha256=h.sha(path))
            if day==contract['recognized_at'][:10]:
                ledger.apply({'id':label+':EXAS:cash-merger','kind':'cash_merger_entitlement',
                    'symbol':'EXAS','known_at':contract['recognized_at'],'recognized_at':contract['recognized_at'],
                    'eligible_quantity':str(ledger.positions['EXAS']),'gross_per_share':contract['gross_per_share'],
                    'source_sha256':contract['completion_source_sha256'],'source_path':contract['completion_source_path'],
                    'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})
            events,_=build_plan(ledger,bundle,acct,bundle['known_at'])
            for event in events:
                event.update(evidence_type=h.EVIDENCE,historical_recording_clock_is_simulated=True)
                ledger.apply(event)
            curve.append(h.detail(ledger,day))
            if day in decisions:seal(day)
        snapshot=ledger.snapshot()
        audit=h.audit_prices_and_chain(acct,ledger.events,snapshot,curve,prices)
        summary=summarize(ledger,curve,audit,name,cost)
        immutable_json(folder/'events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot})
        immutable_json(folder/'daily_curve.json',curve)
        immutable_json(folder/'audit.json',audit)
        immutable_json(folder/'summary.json',summary)
        return {'account':label,'elapsed_seconds':time.monotonic()-started,'summary':summary}
    except Exception as error:
        immutable_json(folder/'failure.json',{'at':datetime.now(timezone.utc).isoformat(),'error':f'{type(error).__name__}: {error}'})
        raise


def run():
    protocol=h.read(HERE/'protocol.json');formation=h.read(HERE/'formation/seal.json')
    parity=h.read(HERE/'adapter_parity.json')
    if parity['status']!='PASS':raise ValueError('Native parity required')
    for path,sha in (formation['sources']|formation['code']|parity['files']).items():
        if h.sha(path)!=sha:raise ValueError('Registered source changed: '+path)
    if h.sha(HERE/'formation/decisions.json')!=formation['decisions_sha256']:raise ValueError('Targets changed')
    out=HERE/'execution';out.mkdir(exist_ok=False)
    code=sorted(HERE.glob('*.py'))
    record={'started_at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':h.sha(HERE/'protocol.json'),
        'formation_seal_sha256':h.sha(HERE/'formation/seal.json'),'adapter_parity_sha256':h.sha(HERE/'adapter_parity.json'),
        'code':{str(p):h.sha(p) for p in code},'accounts':22,'workers':2,'orders_enabled':False}
    immutable_json(out/'implementation_seal.json',record);(out/'code').mkdir()
    for p in code:shutil.copyfile(p,out/'code'/p.name)
    _,prices,_,_,_,actions,_=load_inputs();decisions=h.read(HERE/'formation/decisions.json')
    (out/'sources').mkdir();cal=h.calendar()
    for date in cal.loc[h.FIRST:h.LAST].index:
        day=str(date.date());prior=str(cal.index[cal.index.get_loc(date)-1].date())
        bundle={'day':day,'market':'US','known_at':(cal.loc[date,'close']+pd.Timedelta(minutes=5)).isoformat(),
            'actual_generated_at':record['started_at_utc'],'evidence_type':h.EVIDENCE,
            'historical_recording_clock_is_simulated':True,
            'bars':{s:{d:rows[d] for d in (prior,day) if d in rows} for s,rows in prices.items()},
            'actions':{s:actions.get(day,[]) if s=='SPY' else [] for s in prices},
            'forecast_sealed':False,'monthend':day in decisions,'decision':decisions.get(day)}
        immutable_json(out/'sources'/(day+'.json'),bundle)
    names=list(protocol['candidates'])+protocol['controls'];results=[];failures=[]
    jobs=[(cost,name) for cost in protocol['costs'] for name in names]
    with ProcessPoolExecutor(max_workers=2) as pool:
        pending={pool.submit(execute_one,job):job for job in jobs}
        for future in as_completed(pending):
            try:
                result=future.result();results.append(result)
                print(json.dumps({'completed':result['account'],'seconds':result['elapsed_seconds'],
                    'net_nav':result['summary']['net_nav'],'done':len(results),'total':len(jobs)}),flush=True)
            except Exception as error:
                failures.append({'job':pending[future],'error':f'{type(error).__name__}: {error}'})
                print(json.dumps(failures[-1]),flush=True)
    for path,expected in (formation['sources']|formation['code']|record['code']).items():
        if h.sha(path)!=expected:raise ValueError('Source changed while running: '+path)
    immutable_json(out/'summary.json',{'completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'accounts':[x['summary'] for x in sorted(results,key=lambda x:x['account'])],
        'failures':failures,'complete':not failures and len(results)==22,
        'evidence_type':h.EVIDENCE,'orders_enabled':False,'independent_oos_verified':False})
    if failures:raise RuntimeError('One or more fixed accounts failed; preserved all outcomes')


if __name__=='__main__':run()
