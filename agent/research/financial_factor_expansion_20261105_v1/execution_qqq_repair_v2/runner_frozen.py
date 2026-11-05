"""Repair zero-EXAS ownership events for QQQ controls; retain v1 failures.

The original unconditional zero-value merger event advanced the account clock
past the same-session QQQ ex-dividend boundary. No EXAS shares means no claim.
Only the two fixed QQQ controls rerun; no signal or cost changes.
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
import time
import pandas as pd
from .formation import HERE, load_inputs
from .run import pay_distributions
from ..factor_combinations_20261105_v1.replay_adapter import ReplayLedger, build_plan
from ..factor_combinations_20261105_v1.run import summarize
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json

def execute_one(job):
    cost, name = job; began = time.monotonic(); out = HERE/'execution_qqq_repair_v2'; folder = out/(cost+'__'+name)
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
            if day == contract['recognized_at'][:10] and ledger.positions['EXAS']:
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
    protocol=h.read(HERE/'protocol.json')
    formation=h.read(HERE/'formation/seal.json')
    old=h.read(HERE/'execution/implementation_seal.json')
    for path,digest in (formation['sources']|formation['code']|old['code']).items():
        if h.sha(path)!=digest: raise ValueError('Frozen original changed: '+path)
    out=HERE/'execution_qqq_repair_v2';out.mkdir(exist_ok=False)
    record={'started_at_utc':datetime.now(timezone.utc).isoformat(),
        'protocol_sha256':h.sha(HERE/'protocol.json'),'code_sha256':h.sha(Path(__file__)),
        'original_runner_sha256':h.sha(HERE/'run.py'),'signal_or_parameter_changes':False,
        'repair':'Skip an EXAS cash-merger entitlement when the account owns zero EXAS shares; no claim is due. Prevents advancing QQQ clock beyond its open ex-dividend event.',
        'jobs':[[c,'qqq_full_monthly'] for c in protocol['costs']], 'orders_enabled':False}
    immutable_json(out/'implementation_seal.json',record)
    shutil.copytree(HERE/'execution/sources',out/'sources')
    shutil.copyfile(Path(__file__),out/'runner_frozen.py')
    results=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for row in pool.map(execute_one,[(c,'qqq_full_monthly') for c in protocol['costs']]):
            results.append(row);print(json.dumps({'repaired':row['account'],'seconds':row['elapsed_seconds']}),flush=True)
    immutable_json(out/'summary.json',{'complete':len(results)==2,'accounts':[r['summary'] for r in results],
        'completed_at_utc':datetime.now(timezone.utc).isoformat(),'orders_enabled':False})


if __name__=='__main__': run()
