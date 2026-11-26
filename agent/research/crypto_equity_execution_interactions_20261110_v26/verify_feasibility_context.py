"""Check observed native planning context against source/fill-reconciled opening equity."""
from collections import defaultdict
import json
from pathlib import Path
import pandas as pd
from common import HERE,read,save,sha

p=read(HERE/'protocol.json');rows=read(HERE/'verified_accounts.json');cases={c['key']:c for c in p['cases']};summaries=[]
for row in rows:
    if row['policy'] not in {'adx_feasible','adx_feasible_buffer'} or not row['complete']:continue
    run=Path(row['run_dir']);a=run/'artifacts';cfg=read(run/'config.json')
    reconciled=read(run/'source_cash_reconciliation.json');daily={r['date']:r for r in reconciled['daily_rows']}
    sources={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in cases[row['key']]['bridge']['sources']}
    fills=defaultdict(list)
    for line in (a/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    checks=defaultdict(list)
    for r in read(a/'entry_feasibility.json'):checks[r['date']].append(r)
    held=defaultdict(float);errors=[];native_checks=blocked=held_exempt=0
    for day,r in daily.items():
        before_cash=r['capital_including_claims']+sum(f['signed_quantity']*f['execution_price']+f['fee'] for f in fills[day])
        opening_equity=before_cash+sum(q*sources[s].loc[pd.Timestamp(day),'open'] for s,q in held.items() if q>1e-9)
        for check in checks[day]:
            assert day in cfg['rebalance_mask'];errors.append(abs(check['open_equity']-opening_equity));native_checks+=1
            assert check['held_exempt']==(held[check['symbol']]>1e-9)
            if check['held_exempt']:
                assert check['allowed'] and check['native_planned_quantity'] is None;held_exempt+=1
            if not check['allowed']:blocked+=1
        for f in fills[day]:held[f['symbol']]+=f['signed_quantity']
    assert max(errors,default=0)<1e-6
    summaries.append({'key':row['key'],'native_entry_checks':native_checks,'blocked_new_entries':blocked,'held_exempt_checks':held_exempt,
        'max_native_open_equity_error':max(errors,default=0),'source_cash_reconciliation_sha256':sha(run/'source_cash_reconciliation.json'),
        'zero_mutations_or_hypothetical_trades':True})
save(HERE/'feasibility_context_validation.json',{'cases':summaries,'expected_candidates':24,'successful_candidate_audits':len(summaries),
    'all_native_entry_checks':sum(r['native_entry_checks'] for r in summaries),'blocked_new_entries':sum(r['blocked_new_entries'] for r in summaries),
    'max_open_equity_error':max((r['max_native_open_equity_error'] for r in summaries),default=0),'independent_return_validation':False})
print('CONTEXT_VERIFIED',len(summaries),'candidate accounts',sum(r['native_entry_checks'] for r in summaries),'native planning checks')
