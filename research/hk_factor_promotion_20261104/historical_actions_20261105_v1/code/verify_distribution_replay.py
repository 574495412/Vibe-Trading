"""Verify saved six-account repaired-signal artifacts in a fresh process."""
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import sys

import audit
import run
from replay_distribution_factors import metrics_check
from verify_distribution_signals import verify as verify_signals


def verify(root):
    root=Path(root).resolve();source=root.parent
    registration=json.loads((root/'registration.json').read_text())
    for path,digest in registration['files'].items():
        if run.sha(path)!=digest:raise ValueError('Changed registered dependency')
    signal_audit=verify_signals(source)
    p,cal,frames,_=run.inputs(run.ROOT/'data/capture_20261104_v2',run.ROOT/'data/tencent_20261104')
    targets={(r['factor'],r['date']):r for r in json.loads((source/'monthly_signal_comparison.json').read_text())}
    actions=json.loads((source/'actions.json').read_text())
    records=json.loads((root/'summary.json').read_text())['accounts']
    old_audits={(r['strategy_id'],r['cost_bps']):r for r in json.loads((root/'independent_arithmetic.json').read_text())['accounts']}
    reports=[]
    for rec in records:
        name,bps=rec['factor'],rec['cost_bps'];path=root/f'{name}_{bps}bps.json'
        if run.sha(path)!=old_audits[name,bps]['result_sha256']:raise ValueError('Saved account hash mismatch')
        account=json.loads(path.read_text());a=audit.audit_account(account,p,cal,frames)
        if not a['arithmetic_consistent']:raise ValueError('Saved account failed independent arithmetic')
        a['metrics']=metrics_check(account,p)
        if rec['corrected_metrics']!=account['metrics']:raise ValueError('Result-summary mismatch')
        for row in account['selections']:
            if row['weights']!=targets[name,row['date']]['corrected_weights']:raise ValueError('Unexpected target')
        for action in actions:
            shares=sum((Decimal(str(f['quantity']))*(1 if f['side']=='BUY' else -1) for f in account['fills']
                        if f['symbol']=='0700.HK' and f['date']<action['ex_date']),Decimal(0))
            if abs(shares)>Decimal('1e-10'):raise ValueError('Unsupported stock-distribution inventory')
        a['result_sha256']=run.sha(path);reports.append(a)
    if len(reports)!=6:raise ValueError('Missing frozen factor/cost account')
    return {'verified_at_utc':datetime.now(timezone.utc).isoformat(),'verifier_sha256':run.sha(__file__),
            'signal_verification':signal_audit,'accounts':reports,'all_consistent':True,
            'orders_enabled':False,'promotion':'NOT_PROMOTED',
            'scope':'Fresh-process saved-result cash, positions, ex-date ownership, next-session price and fees, targets and metrics. Fractional model; no full execution/source/action certification.'}


if __name__=='__main__':
    root=Path(sys.argv[1]);result=verify(root)
    with (root/'persisted_verification.json').open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({'accounts':len(result['accounts']),'checked_account_days':sum(a['checked_days'] for a in result['accounts']),
                      'checked_fills':sum(a['checked_fills'] for a in result['accounts']),
                      'signal_cells':result['signal_verification']['factor_cells_checked'],'all_consistent':result['all_consistent']}))
