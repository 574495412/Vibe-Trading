"""Paired execution effects. No parameter search and no additive attribution."""
from datetime import date, datetime, timezone
from decimal import Decimal as D
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from agent.research.funding_execution_rd_20261106_v1.run import HERE, MODES, read, save, sha


def mean(items):
    values=list(items)
    return sum(values)/len(values) if values else None


def main():
    p=read(HERE/'protocol.json');folder=HERE/'runs/v1';accounts=[];lookup={}
    for mode in MODES:
        for s in read(folder/mode/'summary.json')['accounts']:
            s=dict(s);key=f"{s['assumption_case']}__{s['cost']}__{s['strategy']}"
            path=folder/mode/(key+'.json.gz')
            with gzip.open(path,'rt') as f:a=json.load(f)
            ts=a['targets'];orders=a['execution_audit'];curve=a['curve']
            years=(date.fromisoformat(curve[-1]['date'])-date(2022,12,30)).days/365.25
            navs={r['date']:D(r['equity']) for r in curve}
            diag={'target_rounding_gap_mean':mean(float(D(t['unused_target_budget'])/D(t['nav'])) for t in ts),
                'same_path_floor_gap_mean':mean(float((D(t['budget'])-sum(D(t['closes'][s])*q for s,q in t['floor_quantities'].items()))/D(t['nav'])) for t in ts),
                'zero_share_positive_targets_mean':mean(sum(q==0 for q in t['target_quantities'].values()) for t in ts),
                'order_attempts':len(orders),'cash_allocator_limited_attempts':sum(o['cash_limited']>0 for o in orders),
                'volume_limited_attempts':sum(o['volume_limited']>0 for o in orders),
                'unfilled_open_notional':sum(o['unfilled']*float(o['reference_open']) for o in orders),
                'cash_limited_open_notional':sum(o['cash_limited']*float(o['reference_open']) for o in orders),
                'avg_receivables_over_nav':mean(float(D(r['receivables'])/D(r['equity'])) for r in curve),
                'fees_plus_slippage_usd':float(D(s['fees_usd'])+D(s['slippage_usd'])),
                'annual_abs_trade_notional_over_daily_nav':sum(float(D(f['price'])*f['quantity']/navs[f['date']]) for f in a['fills'] if f['date'] in navs)/years,
                'scope':'Actual path; repeated retry attempts not unique orders; not causal/additive P&L decomposition',
                'partial_prefix_only':not s['full_window']}
            s['diagnostics']=diag;s['account_sha256']=sha(path)
            lookup[mode,s['strategy'],s['cost'],s['assumption_case']]=s;accounts.append(s)
    pairs=[]
    for mode in MODES[1:]:
        for name in p['names']:
            for cost in p['costs']:
                for case in p['assumptions']:
                    base=lookup['baseline',name,cost,case];new=lookup[mode,name,cost,case]
                    complete=base['full_window'] and new['full_window']
                    pair={'mode':mode,'strategy':name,'cost':cost,'assumption_case':case,'both_full':complete,
                          'counterfactual_only':mode!='tracking_rounding','metric_deltas':None}
                    if complete:
                        pair['metric_deltas']={k:new['metrics'][k]-base['metrics'][k] for k in ['total_return','cagr','max_drawdown','average_gross','seen_2026_holdout_return']}
                        pair['calendar_return_deltas']={y:new['metrics']['calendar_returns'][y]-base['metrics']['calendar_returns'][y] for y in ['2023','2024','2025','2026']}
                    pairs.append(pair)
    improvements={}
    for name in ['EQ','EQ_M12','M12_common']:
        rows=[x for x in pairs if x['mode']=='tracking_rounding' and x['strategy']==name]
        improvements[name]={'four_case_improvement':all(x['both_full'] and x['metric_deltas']['total_return']>0 for x in rows),
                           'positive_cases':sum(x['both_full'] and x['metric_deltas']['total_return']>0 for x in rows),'cases':len(rows)}
    assert not any(v['four_case_improvement'] for v in improvements.values()),'Registered continuation gate changed; review evidence before any new experiment'
    for s in accounts:
        if not s['metrics']:s['economic_pass']=None;continue
        spy=lookup[s['mode'],'SPY',s['cost'],s['assumption_case']]['metrics']
        s['net_cagr_gap_same_mode_spy']=s['metrics']['cagr']-spy['cagr']
        s['economic_pass']=s['net_cagr_gap_same_mode_spy']>0 and s['metrics']['max_drawdown']<=.35
        s['admitted']=False
    result={'at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(HERE/'protocol.json'),
            'analysis_code_sha256':sha(__file__),'accounts':accounts,'paired_deltas':pairs,
            'decision':{'status':'REJECTED_NO_REPEATABLE_FACTOR_FUNDING_INCREMENT','factor_applications':improvements,
                        'new_factor_added':False,'new_factor_reason':'Frozen repeatable funding increment gate failed;stop this path',
                        'candidate_rules':1,'paper_admission':False,'native_execution_parity':False},
            'account_scenarios':len(accounts),'complete_accounts':sum(a['full_window'] for a in accounts),
            'incomplete_accounts':sum(not a['full_window'] for a in accounts),
            'limits':['Already-seen 2023-2026 history, not independent OOS','Fixed2022 cohort, not rolling all-market PIT',
                      'Whole-common control stops at MRO under candidate,PARA otherwise;no full result',
                      'Paired single-mode effects include path interactions;must not add',
                      'Counterfactuals not venue-validated tradable candidates','Candidate failure does not prove all possible allocations fail'],
            'orders_enabled':False}
    save(HERE/'results_summary.json',result)
    print(json.dumps({'decision':result['decision'],'complete':result['complete_accounts'],'incomplete':result['incomplete_accounts']},ensure_ascii=False))


if __name__=='__main__':main()
