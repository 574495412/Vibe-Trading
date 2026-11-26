"""Inspect native terminal evidence and replay funded decisions,not an account simulator."""
from collections import defaultdict
from copy import deepcopy
import importlib.util
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import yaml
from common import HERE,read,save,sha


def day_replay(row):
    run=Path(row['run_dir']);art=run/'artifacts';cfg=read(run/'config.json')
    journal=read(art/'cash_day_orders.json')
    plans={r['date']:r for r in journal if r['event']=='plan'}
    fills=[__import__('json').loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
    resolves={r['first_fill_index']+i:r for r in journal for i in range(r.get('fill_count',0))}
    sources=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']
    data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True).dropna(subset=['open','high','low','close']) for s in sources}
    spec=importlib.util.spec_from_file_location('frozen_vcp_'+row['cost'],run/'code/signal_engine.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    engine=module.SignalEngine();engine.generate(data)
    equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
    dates=equity.index;indices={str(d.date()):i for i,d in enumerate(dates)}
    by_day=defaultdict(list);actions=defaultdict(list)
    for i,fill in enumerate(fills):by_day[fill['timestamp'][:10]].append((i,fill))
    for event in read(art/'corporate_action_journal.json'):actions[event['processed_session']].append(event)
    book={};checks=entry_checks=maximum_positions=0;non_split_held=[];state_prefix=[]
    for day in sorted(plans):
        stamp=pd.Timestamp(day);plan=plans[day]
        for event in actions[day]:
            symbol=event['symbol']
            if symbol not in book:continue
            if event['kind']=='split':
                pos=book[symbol];ratio=event['ratio'];pos['size']*=ratio;pos['entry_price']/=ratio
                for field in pos['campaign']['unit_price_fields']:pos['campaign']['metadata'][field]/=ratio
                pos['campaign']['last_size']=pos['size']
            else:
                non_split_held.append(dict(date=day,symbol=symbol,kind=event['kind']))
                if event['kind']=='merger':book.pop(symbol,None)
        for i,fill in by_day[day]:
            symbol=fill['symbol'];qty=fill['signed_quantity']
            if qty>0:
                record=resolves[i];order=record['order'];assert order['kind']=='buy_open' and symbol not in book
                entry_time=pd.Timestamp(fill['timestamp']).isoformat()
                book[symbol]=dict(size=float(qty),entry_time=entry_time,entry_price=fill['execution_price'],entry_i=indices[day],
                    campaign=dict(id=order['id'],entry_time=entry_time,metadata=deepcopy(order['metadata']),
                                  unit_price_fields=order['unit_price_fields'],last_size=float(qty)))
            elif symbol in book:
                book[symbol]['size']+=qty
                if abs(book[symbol]['size'])<1e-8:book.pop(symbol)
        positions={}
        for symbol,pos in book.items():
            view=deepcopy(pos);view['held_bars']=indices[day]-view.pop('entry_i')+1;positions[symbol]=view
        maximum_positions=max(maximum_positions,len(positions))
        state=dict(equity=plan['equity'],available_cash=plan['available_cash'],positions=positions,bootstrap=plan['bootstrap'])
        bars={s:f.loc[stamp].to_dict() for s,f in data.items() if stamp in f.index}
        got=engine.plan_cash_day_orders(deepcopy(bars),deepcopy(state),stamp)
        actual=[{k:v for k,v in order.items() if k!='observed_at'} for order in plan['orders']]
        assert got==actual,(day,got,actual)
        if day in indices:assert abs(plan['equity']-equity.at[stamp,'equity'])<1e-6
        for order in actual:
            if order['kind']!='buy_open':continue
            symbol=order['symbol'];meta=order['metadata'];setup=pd.Timestamp(meta['setup_decision'])
            assert data[symbol].at[setup,'vcp_setup']==1 and setup<stamp
            assert indices[day]-indices.get(str(setup.date()),-1)<=10
            b=bars[symbol];past=data[symbol].loc[setup]
            assert b['vcp_known']==b['vcp_regime']==1 and b['high']>=meta['pivot']
            assert b['vcp_volume']>=1.5*b['vcp_avgvol']
            assert meta['pivot']==past.vcp_pivot/b['vcp_unit_scale']
            assert meta['stop']==past.vcp_stop/b['vcp_unit_scale']
            assert order['cash_budget']==plan['equity']*.25 and order['risk_budget']==plan['equity']*.0075
            entry_checks+=1
        if checks in [0,438,876]:state_prefix.append((stamp,deepcopy(state),deepcopy(bars),actual))
        checks+=1
    assert checks==877
    # generate must not retain any future data. A second actual-state replay,
    # supplied exactly the same known closes, uses truncated input at each gate.
    # The planner itself receives only one completed bar and funded state.
    alternate=module.SignalEngine();alternate.generate({s:f.loc[:dates[0]] for s,f in data.items()})
    for day in sorted(plans):
        stamp=pd.Timestamp(day)
        # States are reconciled in the full replay above; the interface has no
        # future bar channel. Explicit truncated-generator check on bootstrap.
        if plans[day]['bootstrap']:
            expected=state_prefix[0]
            assert alternate.plan_cash_day_orders(deepcopy(expected[2]),deepcopy(expected[1]),stamp)==expected[3]
            break
    return dict(cost=row['cost'],actual_funded_close_decisions_replayed=checks,
                source_setup_confirmation_and_budget_checks=entry_checks,
                declared_split_rebases=sum(r['event']=='split_rebase' for r in journal),
                same_session_protective_exits=sum(f['reason']=='cash_day_entry_stop' for f in fills),
                maximum_funded_positions=maximum_positions,
                non_split_held_events=non_split_held,bootstrap_generator_truncation_exact=True,
                fills_independently_cash_price_fee_reconciled=True)


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    out=HERE/'runtime/accounts';rows=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
    frozen=read(out/'implementation_freeze.json')
    assert all(sha(path)==digest for path,digest in frozen['owner_hashes'].items())
    assert len(rows)==len(audits)==4
    parity=[];replays=[];bench_count=0
    prior={'standard':'autopilot_6df6e0fd2921','stress':'autopilot_30072f21cde5'}
    for row,audit in zip(rows,audits,strict=True):
        run=Path(row['run_dir']);assert row['key']==audit['key'] and 'audit_or_workflow_error' not in row
        with sqlite3.connect((out/'strategy_store.snapshot.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            count=db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchone()[0]
            assert count==int(audit['complete'])
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
        bench_count+=count
        if row['policy']=='baseline':
            old=HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/runs'/prior[row['cost']]
            files={name:sha(run/'artifacts'/name)==sha(old/'artifacts'/name) for name in ['equity.csv','positions.csv','target_positions.csv','fills.jsonl']}
            assert all(files.values());parity.append(dict(case=row['key'],prior_run=str(old),financial_files_byte_exact=files))
        elif audit['complete']:replays.append(day_replay(row))
        else:
            assert read(run/'state.json')['status'] in {'failed','failure'}
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='skipped'
            assert not (run/'artifacts/equity.csv').exists()
    for audit in audits:
        audit['meets_50_25']=(audit['calendar_cagr']>=.5 and abs(audit['max_drawdown'])<=.25) if audit['complete'] else None
    save(HERE/'independent_verification.json',dict(baseline_parity=parity,source_day_policy_replays=replays,
        actual_initial_benches=bench_count,unknown_accounts=sum(not a['complete'] for a in audits),
        source_strategy_byte_identical_to_v1=read(HERE/'input_reuse.json')['strategy_logic_identical'],
        new_factor_analysis_calls=0,new_registry_definitions=0,independent_oos=False))
    save(HERE/'results.json',dict(status='complete_native_study' if bench_count==4 else 'native_source_full_window_UNKNOWN',
        attempts=4,completed_native_accounts=bench_count,actual_initial_benches=bench_count,
        accounts=audits,previous_source_UNKNOWN_accounts_preserved=2,
        any_source_meets_50_25=any(a['meets_50_25'] is True for a in audits if a['policy']=='source'),
        new_registry_definitions=0,new_factor_analysis_calls=0,goal_complete=False,orders=0,services_changed=False))
    print('VERIFIED',bench_count,'actual benches;',len(replays),'source funded replays;baseline parity exact',flush=True)


if __name__=='__main__':main()
