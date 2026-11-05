"""All fixed hypotheses through the unchanged native account and fill planner."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
import time
import pandas as pd
from .formation import HERE, load_inputs
from ..factor_combinations_20261105_v1.replay_adapter import ReplayLedger, build_plan
from ..factor_combinations_20261105_v1.run import summarize
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def payment_schedule(actions, cal):
    due = {}
    for symbol, rows in actions.items():
        for ex, action in rows.items():
            if not h.FIRST < ex <= h.LAST or action['pay_date'] > h.LAST:
                continue
            session = cal.index[cal.index >= pd.Timestamp(action['pay_date'])][0]
            day = str(session.date())
            due.setdefault(day, []).append({'symbol':symbol, **action})
    return due


def pay_distributions(ledger, bundle, label, cal):
    """Modeled issuer payment-date cash, after close, never backdated to ex-date."""
    for row in bundle['payments_due']:
        ex_open = cal.loc[pd.Timestamp(row['ex_date']), 'open'].isoformat()
        entitlement = ledger.entitlements.get(row['symbol'] + ':' + ex_open)
        if entitlement is None:
            continue
        receipt = ledger.receivables.get(entitlement)
        if receipt is None or receipt['kind'] != 'dividend':
            raise ValueError('Duplicate or invalid distribution payment')
        ledger.apply({'id':label+':payment:'+row['symbol']+':'+row['ex_date'],
            'kind':'dividend_payment','known_at':bundle['known_at'],'entitlement_id':entitlement,
            'amount':str(receipt['amount']),'issuer_record':row,
            'cash_availability_model':'FIRST_SESSION_ON_OR_AFTER_ISSUER_PAY_DATE_CLOSE_PLUS_5MIN',
            'source_path':bundle['path'],'source_sha256':bundle['source_sha256'],
            'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})


def execute_one(job):
    cost, name = job; began = time.monotonic(); out = HERE/'execution'; folder = out/(cost+'__'+name)
    folder.mkdir(exist_ok=False)
    try:
        protocol = h.read(HERE/'protocol.json'); decisions = h.read(HERE/'formation/decisions.json')
        _, prices, contract, _ = load_inputs(); cal = h.calendar(); dates = cal.loc[h.FIRST:h.LAST].index
        original = next(a for a in h.read(h.CROSS/'validation_policy_v1.json')['accounts'] if a['market']=='US')
        first = h.read(out/'sources'/(h.FIRST+'.json')); label = folder.name
        account = {**original, **protocol['costs'][cost], 'id':label,'candidate':name,'symbols':list(prices),
            'created_at':first['known_at'],'mode':'research_validation_paper','orders_enabled':False,
            'max_target_gross':'1' if name.endswith('_full_monthly') else '.8',
            'economic_admission':'NOT_PROMOTED','evidence_type':h.EVIDENCE,
            'actual_generated_at':h.read(out/'implementation_seal.json')['started_at_utc'],
            'cash_merger_contract':contract,'adapter_sha256':h.sha(h.HERE/'historical_merger_ledger.py'),
            'historical_recording_clock_is_simulated':True}
        ledger = ReplayLedger(account)
        def target(day):
            date = pd.Timestamp(day); following = cal.index[cal.index.get_loc(date)+1]
            path = out/'sources'/(day+'.json'); bundle = h.read(path)
            known = (pd.Timestamp(bundle['known_at'])+pd.Timedelta(minutes=1)).isoformat()
            ledger.apply({'id':label+':target:'+day,'kind':'target','known_at':known,
                'signal_at':cal.loc[date,'close'].isoformat(),'decision_session':day,
                'execute_at':cal.loc[following,'open'].isoformat(),'expires_at':cal.loc[following,'close'].isoformat(),
                'weights':decisions[day]['allocations'][name]['weights'],
                'marks':{s:prices[s].get(day,{}).get('close') for s in prices},
                'rules':{s:{'known_at':known,'valid_from':known,
                    'valid_until':(cal.loc[following,'close']+pd.Timedelta(seconds=1)).isoformat(),
                    'step':'1','min_qty':'1','min_notional':'0','historical_rule_certified':False,
                    'rule_meaning':'DECLARED_WHOLE_SHARE_MODEL'} for s in prices},
                'source_path':str(path),'source_sha256':h.sha(path),'evidence_type':h.EVIDENCE,
                'historical_recording_clock_is_simulated':True})
        target(h.FIRST); curve = []
        for date in dates[1:]:
            day = str(date.date()); path = out/'sources'/(day+'.json'); bundle = h.read(path)
            bundle.update(path=str(path),source_sha256=h.sha(path))
            if day == contract['recognized_at'][:10]:
                ledger.apply({'id':label+':EXAS:cash-merger','kind':'cash_merger_entitlement','symbol':'EXAS',
                    'known_at':contract['recognized_at'],'recognized_at':contract['recognized_at'],
                    'eligible_quantity':str(ledger.positions['EXAS']),'gross_per_share':contract['gross_per_share'],
                    'source_sha256':contract['completion_source_sha256'],'source_path':contract['completion_source_path'],
                    'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})
            events, _ = build_plan(ledger,bundle,account,bundle['known_at'])
            for event in events:
                event.update(evidence_type=h.EVIDENCE,historical_recording_clock_is_simulated=True)
                ledger.apply(event)
            pay_distributions(ledger,bundle,label,cal)
            curve.append(h.detail(ledger,day))
            if day in decisions: target(day)
        snapshot = ledger.snapshot()
        audit = h.audit_prices_and_chain(account,ledger.events,snapshot,curve,prices)
        summary = summarize(ledger,curve,audit,name,cost)
        for filename, value in [('events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot}),
                                ('daily_curve.json',curve),('audit.json',audit),('summary.json',summary)]:
            immutable_json(folder/filename,value)
        return {'account':label,'elapsed_seconds':time.monotonic()-began,'summary':summary}
    except Exception as error:
        immutable_json(folder/'failure.json',{'at':datetime.now(timezone.utc).isoformat(),'error':f'{type(error).__name__}: {error}'})
        raise


def run():
    protocol = h.read(HERE/'protocol.json'); formation = h.read(HERE/'formation/seal.json')
    parity = h.read(HERE.parent/'factor_combinations_20261105_v1/adapter_parity.json')
    if parity['status'] != 'PASS': raise ValueError('Native adapter parity required')
    for path, digest in (formation['sources']|formation['code']|parity['files']).items():
        if h.sha(path) != digest: raise ValueError('Frozen input changed: '+path)
    if h.sha(HERE/'formation/decisions.json') != formation['decisions_sha256']: raise ValueError('Targets changed')
    out = HERE/'execution'; out.mkdir(exist_ok=False)
    paths = list(HERE.glob('*.py'))+[HERE.parent/'factor_combinations_20261105_v1/run.py']
    record = {'started_at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':h.sha(HERE/'protocol.json'),
        'formation_seal_sha256':h.sha(HERE/'formation/seal.json'),'code':{str(p):h.sha(p) for p in paths},
        'accounts':20,'workers':4,'orders_enabled':False}
    immutable_json(out/'implementation_seal.json',record); (out/'code').mkdir()
    for p in HERE.glob('*.py'): shutil.copyfile(p,out/'code'/p.name)
    _, prices, _, actions = load_inputs(); decisions = h.read(HERE/'formation/decisions.json'); cal = h.calendar()
    due = payment_schedule(actions,cal); (out/'sources').mkdir()
    for date in cal.loc[h.FIRST:h.LAST].index:
        day = str(date.date()); prior = str(cal.index[cal.index.get_loc(date)-1].date())
        bundle = {'day':day,'market':'US','known_at':(cal.loc[date,'close']+pd.Timedelta(minutes=5)).isoformat(),
            'actual_generated_at':record['started_at_utc'],'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True,
            'bars':{s:{d:rows[d] for d in (prior,day) if d in rows} for s,rows in prices.items()},
            'actions':{s:[{'date':day,'kind':'dividends','amount':actions[s][day]['amount']}] if s in actions and day in actions[s] else [] for s in prices},
            'payments_due':due.get(day,[]),'forecast_sealed':False,'monthend':day in decisions,'decision':decisions.get(day)}
        immutable_json(out/'sources'/(day+'.json'),bundle)
    jobs = [(cost,name) for cost in protocol['costs'] for name in list(protocol['candidates'])+protocol['controls']]
    results = []; failures = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        pending = {pool.submit(execute_one,j):j for j in jobs}
        for f in as_completed(pending):
            try:
                result = f.result(); results.append(result)
                print(json.dumps({'completed':result['account'],'seconds':result['elapsed_seconds'],'done':len(results),'total':len(jobs)}),flush=True)
            except Exception as error:
                failures.append({'job':pending[f],'error':f'{type(error).__name__}: {error}'})
                print(json.dumps(failures[-1]),flush=True)
    for path, digest in (formation['sources']|formation['code']|record['code']).items():
        if h.sha(path) != digest: raise ValueError('Source changed during run: '+path)
    immutable_json(out/'summary.json',{'completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'accounts':[r['summary'] for r in sorted(results,key=lambda x:x['account'])],'failures':failures,
        'complete':not failures and len(results)==20,'orders_enabled':False,'independent_oos_verified':False})
    if failures: raise RuntimeError('Failed accounts preserved')


if __name__ == '__main__':
    run()
