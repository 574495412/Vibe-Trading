"""Re-plan a known full native account and demand event-for-event parity."""
from datetime import datetime,timezone
from pathlib import Path
import time

from .replay_adapter import ReplayLedger,build_plan
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE=Path(__file__).resolve().parent


def verify():
    started=time.monotonic()
    folder=h.HERE/'historical_execution_20261105_v1/negaccr_equal_weight'
    saved=h.read(folder/'events_and_snapshot.json')
    events=saved['events']; snapshot=saved['snapshot']; account=snapshot['policy']
    targets={e['decision_session']:e for e in events if e['kind']=='target'}
    mergers={e['recognized_at'][:10]:e for e in events if e['kind']=='cash_merger_entitlement'}
    checkpoints=[e for e in events if e['kind']=='source_checkpoint']
    ledger=ReplayLedger(account); ledger.apply(targets[h.FIRST]);curve=[]
    for e in checkpoints:
        path=Path(e['source_path']); bundle=h.read(path)
        bundle.update(path=str(path),source_sha256=h.sha(path))
        day=bundle['day']
        if day in mergers:ledger.apply(mergers[day])
        planned,_=build_plan(ledger,bundle,account,bundle['known_at'])
        for row in planned:
            row.update(evidence_type=h.EVIDENCE,historical_recording_clock_is_simulated=True)
            ledger.apply(row)
        curve.append(h.detail(ledger,day))
        if day in targets:ledger.apply(targets[day])
    if ledger.events!=events or ledger.snapshot()!=snapshot:
        raise ValueError('Accelerated planner/ledger differs from authoritative saved native account')
    if curve!=h.read(folder/'daily_curve.json'):
        raise ValueError('Daily account differs')
    before=ledger.snapshot()
    bad={**events[-1],'id':'invalid-transaction-check','kind':'fill','order_id':'absent-order',
         'execution_at':events[-1]['known_at'],'settles_at':events[-1]['known_at'],
         'quantity':'1','price':'-1','observed_capacity':'1','reference_open':'1'}
    try:ledger.apply(bad)
    except (ValueError,KeyError):pass
    else:raise ValueError('Invalid transaction accepted')
    if ledger.snapshot()!=before:raise ValueError('Failed transaction changed state')
    ledger.apply(events[-1])
    if ledger.snapshot()!=before:raise ValueError('Duplicate event changed state')
    result={'status':'PASS','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'events_identical':len(events),'daily_account_records_identical':len(curve),
        'full_snapshot_identical':True,'rejected_transaction_atomic':True,'idempotency':True,
        'elapsed_seconds':time.monotonic()-started,
        'files':{str(p):h.sha(p) for p in [Path(__file__),HERE/'replay_adapter.py',
            folder/'events_and_snapshot.json',folder/'daily_curve.json',h.CROSS/'paper_ledger.py',
            h.CROSS/'validation_accounts.py',h.HERE/'historical_merger_ledger.py']},
        'limits':'Offline adapter suppresses unused apply return values. No execution/accounting formula changes; live files untouched.'}
    immutable_json(HERE/'adapter_parity.json',result)
    print(__import__('json').dumps(result),flush=True)


if __name__=='__main__':verify()
