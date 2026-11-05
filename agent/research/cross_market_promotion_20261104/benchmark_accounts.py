"""Prospective matched research controls; no broker, actual fills or admission.

Decisions are paired to immutable candidate targets. Initial controls may be
registered after that target but must be sealed before its future execution.
All later marks/fills use the same source adapter and financial model.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path

try:
    from .market_inputs import ROOT, LOADERS, checked, read, sha, when
    from .paper_ledger import D, digest
    from .paper_store import Store
    from .validation_accounts import build_plan
except ImportError:
    from market_inputs import ROOT, LOADERS, checked, read, sha, when
    from paper_ledger import D, digest
    from paper_store import Store
    from validation_accounts import build_plan


def parent_targets(directory):
    """Reconstruct the candidate, then bind each target to its journal bytes."""
    targets=[]
    with Store(directory) as store:
        policy=copy.deepcopy(store.ledger.policy)
        for path in sorted((directory/'events').glob('*.json')):
            row=read(path)
            for event in row.get('events',[row.get('event')]):
                if event['kind']=='target':
                    if store.ledger.seen[event['id']]!=digest(event):raise ValueError('Parent target changed')
                    targets.append({'event':event,'record_path':str(path),'record_sha256':sha(path)})
    return policy,targets


def control_weights(target,policy,source):
    symbols=policy['symbols'];market=policy['market']
    if set(target['weights'])!=set(symbols) or set(target['marks'])!=set(symbols):
        raise ValueError('Parent universe changed')
    eligible={s:source['members'][s]['eligible_for_reference_weights'] is True for s in symbols} if market=='US' else dict.fromkeys(symbols,True)
    if any(eligible[s] and (target['marks'][s] is None or D(target['marks'][s])<=0) for s in symbols):
        raise ValueError('Eligible control member has no valid reference mark')
    if any(D(target['weights'][s]) and not eligible[s] for s in symbols):raise ValueError('Parent owns ineligible member')
    gross=sum((D(v) for v in target['weights'].values()),D(0))
    if policy['comparison']=='fixed_80_equal_weight':gross=D('.8')
    elif policy['comparison']!='matched_target_gross_equal_weight':raise ValueError('Unknown control method')
    if gross<0 or gross>D(policy['max_target_gross']):raise ValueError('Invalid target gross')
    count=sum(eligible.values())
    if not count and gross:raise ValueError('No eligible control universe')
    each=(gross/count).quantize(Decimal('1e-18'),rounding=ROUND_FLOOR) if count else D(0)
    return {s:str(each if eligible[s] else D(0)) for s in symbols}


def paired_target(ledger,item,now):
    parent=item['event'];policy=ledger.policy
    identity='paired:'+policy['parent_account']+':'+parent['id']
    if identity in ledger.seen:return None
    if not when(parent['known_at'])<=when(now)<when(parent['execute_at']):
        raise ValueError('Missed control entry; retrospective matching is forbidden')
    source=checked(parent['source_path'],parent['source_sha256'])
    if policy['market']=='CRYPTO' and when(now)>when(source['forecast_deadline_utc']):
        raise ValueError('Missed crypto control quantity-freeze deadline')
    # The source and reference prices remain exactly those of the candidate,
    # including initial bootstrapping from a source captured before creation.
    return {**copy.deepcopy(parent),'id':identity,'known_at':now,
            'weights':control_weights(parent,policy,source),
            'benchmark_parent':{'account':policy['parent_account'],'event_id':parent['id'],
                'target_sha256':digest(parent),'record_path':item['record_path'],
                'record_sha256':item['record_sha256'],'original_known_at':parent['known_at']},
            'benchmark_protocol_sha256':policy['benchmark_protocol_sha256'],
            'comparison':policy['comparison'],'own_nav_sizing':True,
            'same_target_gross_is_not_equal_volatility':True}


def plan_control(ledger,bundle,targets,now):
    events,status=build_plan(ledger,bundle,ledger.policy,now,allow_targets=False)
    working=copy.deepcopy(ledger)
    for event in events:working.apply(event)
    for item in targets:
        event=paired_target(working,item,now)
        if event is not None:
            working.apply(event);events.append(event);status='PAIRED_FUTURE_CONTROL_TARGET_SEALED'
    return events,status


def control_policy(parent,definition,registration,created):
    return {**parent,**definition,'candidate':'prospective_control:'+definition['comparison'],
            'created_at':created,'registered_at':registration['registered_at'],
            'benchmark_protocol_sha256':digest(registration),
            'parent_policy_sha256':digest(parent),'historical_returns_inherited':False,
            'initial_decision':'paired candidate target sealed before its future entry',
            'comparison_limits':'Matched target gross is not equal realized gross or volatility; own NAV and whole lots differ. Fixed80 crypto is weekly rebalanced, not buy-and-hold.'}


def process(definition,registration,root):
    parent,targets=parent_targets(root/definition['parent_account'])
    if digest(parent)!=registration['parent_policy_sha256'][definition['parent_account']]:
        raise ValueError('Candidate policy changed after comparison registration')
    directory=root/definition['id'];path=directory/'policy.json'
    created=read(path)['created_at'] if path.exists() else datetime.now(timezone.utc).isoformat()
    policy=control_policy(parent,definition,registration,created)
    with Store(directory,policy) as store:
        bundle=LOADERS[policy['market']]();now=datetime.now(timezone.utc).isoformat()
        events,status=plan_control(store.ledger,bundle,targets,now)
        snapshot=store.apply_many(events)
        result={'checked_at':now,'account':definition['id'],'parent':definition['parent_account'],
                'status':status,'comparison':definition['comparison'],'source':bundle['path'],
                'formal_promotion':'NOT_PROMOTED','orders_enabled':False,
                'simulated_order_count':len(snapshot['orders']),'simulated_fill_count':len(snapshot['fills']),
                'snapshot':snapshot}
        temporary=directory/'latest.tmp';temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(directory/'latest.json')
    return {k:v for k,v in result.items() if k!='snapshot'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT/'runtime/validation_accounts')
    parser.add_argument('--policy',type=Path,default=ROOT/'benchmark_policy_v1.json')
    args=parser.parse_args();registration=read(args.policy);results=[]
    if registration['orders_enabled'] is not False:raise ValueError('Only research controls allowed')
    if sha(ROOT/'validation_policy_v1.json')!=registration['parent_registration_file_sha256']:
        raise ValueError('Candidate registration changed')
    for definition in registration['controls']:
        try:results.append(process(definition,registration,args.root))
        except Exception as error:
            results.append({'account':definition['id'],'status':'CONTROL_INPUT_OR_ACCOUNT_ERROR',
                            'error':f'{type(error).__name__}: {error}','orders_enabled':False,'formal_promotion':'NOT_PROMOTED'})
    status={'generated_at':datetime.now(timezone.utc).isoformat(),'accounts':results,
            'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    tmp=args.root/'benchmarks.tmp';tmp.write_text(json.dumps(status,indent=2)+'\n');tmp.replace(args.root/'benchmarks.json')
    print(json.dumps(status,indent=2))
    return 2 if any(r['status']=='CONTROL_INPUT_OR_ACCOUNT_ERROR' for r in results) else 0


if __name__=='__main__':raise SystemExit(main())
