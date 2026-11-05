"""Prioritize one truly sealed crypto forecast and its two model controls.

No new strategy, deadline, policy, ledger, fill model or real-order capability.
Native consumers retain their checks and atomic per-account journals. One shared
verified source is pinned for this process so all three accounts see the same
capture. Skips ordinary/expired observations; never backfills a forecast.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

try:
    from . import validation_accounts as candidates
    from . import benchmark_accounts as controls
    from .market_inputs import ROOT,latest_crypto,read,checked,when,sha
except ImportError:
    import validation_accounts as candidates
    import benchmark_accounts as controls
    from market_inputs import ROOT,latest_crypto,read,checked,when,sha


def utc_now():return datetime.now(timezone.utc)


def advance(root,registration,comparison,bundle):
    """Native candidate first, then only its paired controls; no other market."""
    started=utc_now()
    result={'started_at_utc':started.isoformat(),'source':bundle['path'],'source_sha256':bundle['source_sha256'],
            'accounts':[],'orders_enabled':False,'promotion':'NOT_PROMOTED',
            'meaning':'Priority dispatch only; model actions are not venue orders or economic admission.'}
    if not bundle['forecast_sealed']:
        return {**result,'status':'SKIPPED_NOT_A_SEALED_FORECAST'}
    source=checked(Path(bundle['path']),bundle['source_sha256']);scheduled=when(source['scheduled_time_utc']);deadline=when(source['forecast_deadline_utc'])
    result.update(scheduled_time_utc=scheduled.isoformat(),deadline_utc=deadline.isoformat())
    if not scheduled<=started<=deadline:
        return {**result,'status':'SKIPPED_OUTSIDE_REGISTERED_FORMATION_WINDOW'}
    account=next(a for a in registration['accounts'] if a['market']=='CRYPTO')
    paired=[a for a in comparison['controls'] if a['parent_account']==account['id']]
    if len(paired)!=2 or {a['comparison'] for a in paired}!={'matched_target_gross_equal_weight','fixed_80_equal_weight'}:
        raise ValueError('Expected exactly the two registered crypto controls')
    if sha(ROOT/'validation_policy_v1.json')!=comparison['parent_registration_file_sha256']:
        raise ValueError('Candidate registration changed')
    original_candidate=candidates.LOADERS['CRYPTO'];original_control=controls.LOADERS['CRYPTO']
    try:
        # Modules may share this dictionary; both originals are captured first.
        candidates.LOADERS['CRYPTO']=lambda:bundle
        controls.LOADERS['CRYPTO']=lambda:bundle
        result['accounts'].append(candidates.process(account,registration,root))
        for definition in paired:
            result['accounts'].append(controls.process(definition,comparison,root))
        result['status']='NATIVE_CRYPTO_CONSUMERS_COMPLETED'
    except Exception as exc:
        # Already sealed journals remain evidence; never undo or silently fill
        # an unsealed control. Native consumers reject late target creation.
        result.update(status='NATIVE_CRYPTO_CONSUMER_ERROR',error=f'{type(exc).__name__}: {exc}')
    finally:
        candidates.LOADERS['CRYPTO']=original_candidate
        controls.LOADERS['CRYPTO']=original_control
    result['finished_at_utc']=utc_now().isoformat()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT/'runtime/validation_accounts')
    parser.add_argument('--output',type=Path,default=ROOT/'runtime/crypto_deadline_pipeline')
    args=parser.parse_args()
    result=advance(args.root,read(ROOT/'validation_policy_v1.json'),read(ROOT/'benchmark_policy_v1.json'),latest_crypto())
    args.output.mkdir(parents=True,exist_ok=True)
    file=args.output/(utc_now().strftime('%Y%m%dT%H%M%S.%fZ')+'.json')
    with file.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps(result,indent=2))
    return 2 if result['status']=='NATIVE_CRYPTO_CONSUMER_ERROR' else 0


if __name__=='__main__':raise SystemExit(main())
