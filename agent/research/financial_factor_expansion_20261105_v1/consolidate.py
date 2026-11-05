"""Retain original technical failures and join their verified economic repair."""
from datetime import datetime, timezone
from pathlib import Path
import json
from .formation import HERE
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def run():
    protocol=h.read(HERE/'protocol.json'); first=h.read(HERE/'execution/summary.json')
    audit=h.read(HERE/'execution/verification.json')
    repair=h.read(HERE/'execution_qqq_repair_v2/summary.json')
    repaired_audit=h.read(HERE/'execution_qqq_repair_v2/verification.json')
    expected_failures={(c,'qqq_full_monthly') for c in protocol['costs']}
    for failures in (first['failures'],audit['failures']):
        if {tuple(f['job']) for f in failures}!=expected_failures:
            raise ValueError('Additional unexplained original failure')
    if any('Out-of-order financial event' not in f['error'] for f in first['failures']):
        raise ValueError('Original failure was not diagnosed chronology issue')
    if len(first['accounts'])!=18 or len(audit['accounts'])!=18 or not repair['complete'] or repaired_audit['status']!='PASS_WITH_DECLARED_LIMITS':
        raise ValueError('Incomplete account review')
    accounts=first['accounts']+repair['accounts']; verified=audit['accounts']+repaired_audit['accounts']
    expected={(c,n) for c in protocol['costs'] for n in list(protocol['candidates'])+protocol['controls']}
    if {(a['cost'],a['strategy']) for a in accounts}!=expected or len(accounts)!=20:
        raise ValueError('Economic family changed')
    paths={cost+'__'+name:str(HERE/('execution_qqq_repair_v2' if name=='qqq_full_monthly' else 'execution')/(cost+'__'+name)) for cost,name in expected}
    for row in verified:
        folder=Path(paths[row['account']])
        for filename,digest in row['artifacts'].items():
            if h.sha(folder/filename)!=digest: raise ValueError('Verified account changed')
    source_paths=[HERE/'execution/summary.json',HERE/'execution/verification.json',
        HERE/'execution_qqq_repair_v2/summary.json',HERE/'execution_qqq_repair_v2/verification.json',
        HERE/'execution_qqq_repair_v2/implementation_seal.json',HERE/'run_repair_v2.py',HERE/'verify_repair_v2.py']
    result={'complete':True,'status':'PASS_WITH_DECLARED_LIMITS','accounts':accounts,'verifications':verified,
        'account_paths':paths,'original_technical_failures_retained':first['failures'],
        'hypotheses_or_parameters_changed':False,'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'sources':{str(p):h.sha(p) for p in source_paths},'orders_enabled':False}
    immutable_json(HERE/'execution_consolidated_v2.json',result)
    print(json.dumps({'valid_accounts':len(accounts),'original_failures_retained':len(first['failures'])}))


if __name__=='__main__': run()
