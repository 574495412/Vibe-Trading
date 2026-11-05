"""Fresh-process full restoration and source/financial checks of a saved scenario."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
from pathlib import Path

from .historical_execution import (
    HERE, STRATEGIES, EVIDENCE, read, sha, load_inputs, audit_prices_and_chain, metrics,
)
from .historical_merger_ledger import MergerLedger
from ..cross_market_promotion_20261104.paper_store import immutable_json


def verify(folder, output_name='persisted_verification.json'):
    record = read(folder/'registration.json')
    for name, expected in record['sources'].items():
        if sha(name) != expected:
            raise ValueError('Registered source changed: '+name)
    policy = read(HERE/'policy.json')
    _,_,prices,_,_ = load_inputs(policy)
    result = {'actual_started_at':datetime.now(timezone.utc).isoformat(),
              'registration_sha256':sha(folder/'registration.json'), 'verifier_sha256':sha(__file__),
              'evidence_type':EVIDENCE,'accounts':[], 'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    dates = None
    candidate_targets = None
    for name in STRATEGIES:
        root = folder/name
        saved = read(root/'events_and_snapshot.json')
        snapshot, events = saved['snapshot'],saved['events']
        targets={e['decision_session']:e for e in events if e['kind']=='target'}
        if candidate_targets is None:
            candidate_targets=targets
        elif set(targets)!=set(candidate_targets):
            raise ValueError('Unpaired candidate/control target dates')
        for day,event in targets.items():
            source=read(event['source_path'])
            decision=source['decision']
            expected=decision['candidate']['reference_weights'] if name==STRATEGIES[0] else decision['control_weights']
            if event['weights']!=expected:
                raise ValueError('Target differs from saved fixed-rule formation')
            parent=candidate_targets[day]
            if any(event[key]!=parent[key] for key in ('signal_at','execute_at','expires_at','marks','rules','source_sha256')):
                raise ValueError('Control execution assumptions are not paired')
            if name!=STRATEGIES[0]:
                residual=sum(map(Decimal,parent['weights'].values()))-sum(map(Decimal,event['weights'].values()))
                if not Decimal(0)<=residual<Decimal('1e-17'):
                    raise ValueError('Control target gross differs beyond declared quantization')
        print(json.dumps({'restoring':name,'events':len(events)}),flush=True)
        restored = MergerLedger.restore(snapshot['policy'],events,snapshot)
        curve = read(root/'daily_curve.json')
        audit = audit_prices_and_chain(snapshot['policy'],events,snapshot,curve,prices)
        summary = read(root/'summary.json')
        computed = metrics([r['nav'] for r in curve],snapshot['policy']['initial_cash'])
        if computed != summary['trading_cost_net_NAV_including_gross_merger_claim']:
            raise ValueError('Persisted performance summary differs')
        times = [r['date'] for r in curve]
        if dates is not None and dates != times:
            raise ValueError('Candidate/control daily windows differ')
        dates = times
        # Verify yearly blocks recombine to the same continuous account.
        with localcontext() as ctx:
            ctx.prec=60
            cumulative=Decimal(1)
            for year in summary['continuous_subperiods'].values():
                cumulative *= 1 + Decimal(year['continuous_account_return'])
            if abs(cumulative-1-Decimal(computed['return'])) > Decimal('1e-24'):
                raise ValueError('Subperiod compounding mismatch')
        claims = [r for r in restored.receivables.values() if r['kind']=='cash_merger_gross']
        if len(claims)!=1 or claims[0]['spendable'] is not False or claims[0]['due_at'] is not None:
            raise ValueError('Merger claim lost its unknown/unspendable status')
        if any(e['kind'] in ('cash_merger_payment','dividend_payment') for e in events):
            raise ValueError('Unexpected cash-distribution payment')
        result['accounts'].append({'strategy':name,'fresh_process_full_restore':'PASS',
             'restored_events':len(events),'independent_arithmetic':audit['arithmetic_audit'],
             'source_priced_fills':audit['source_fills_checked'],'daily_marks':len(curve),
             'cash_merger_payment_not_imputed':True,
             'artifact_sha256':{p.name:sha(p) for p in (root/'events_and_snapshot.json',root/'daily_curve.json',root/'summary.json')}})
        print(json.dumps(result['accounts'][-1]),flush=True)
    result.update(status='PASS_WITH_DECLARED_SCENARIO_LIMITS',actual_completed_at=datetime.now(timezone.utc).isoformat(),
                  verified_registered_source_files=len(record['sources']))
    if sha(__file__) != result['verifier_sha256']:
        raise ValueError('Verifier source changed during execution')
    immutable_json(folder/output_name,result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario',type=Path)
    parser.add_argument('--output-name',default='persisted_verification.json')
    args=parser.parse_args()
    if Path(args.output_name).name!=args.output_name:
        raise ValueError('Output must be a filename in the scenario directory')
    verify(args.scenario.resolve(),args.output_name)
