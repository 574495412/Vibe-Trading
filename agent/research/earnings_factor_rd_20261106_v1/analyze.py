"""Return/increment and share-rounding diagnostics; no model tuning."""
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import gzip,json,sys
import numpy as np

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from agent.research.earnings_factor_rd_20261106_v1.prepare import HERE,read,save,sha
from agent.research.earnings_factor_rd_20261106_v1.run import inputs


def main():
    folder=HERE/'runs/v2_ctlt'; summary=read(folder/'summary.json');p,prices,_,_,_=inputs();formation=read(HERE/'formation/decisions.json')
    diagnostics=[];lookup={(r['strategy'],r['cost'],r['assumption_case']):r for r in summary['accounts']}
    for a in summary['accounts']:
        key=f"{a['assumption_case']}__{a['cost']}__{a['strategy']}"
        with gzip.open(folder/(key+'.json.gz'),'rt') as f:account=json.load(f)
        curve=account['curve'];navs={r['date']:D(r['equity']) for r in curve};navs['2022-12-30']=D(10000)
        roundings=[];zero_slots=[]
        for day,row in formation.items():
            if day not in navs:continue
            allocation=row['allocations'][a['strategy']]; nav=navs[day]
            desired=D(0); zeros=0
            for s,w in allocation['weights'].items():
                if D(w):
                    price=D(prices[s][day]['close']);qty=int(nav*D(w)/price)
                    desired+=qty*price;zeros+=qty==0
            roundings.append(float(D(allocation['target_gross'])-desired/nav));zero_slots.append(zeros)
        fee_plus_slip=float(D(a['fees_usd'])+D(a['slippage_usd']))
        years=(datetime.fromisoformat(curve[-1]['date'])-datetime(2022,12,30)).days/365.25 if curve else None
        turn=sum(float(D(f['price'])*f['quantity']/navs[f['date']]) for f in account['fills'] if f['date'] in navs)/years if years else None
        entry={'account':key,'complete':a['full_window'],'cash_rounding_target_gap_mean':float(np.mean(roundings)) if roundings else None,
            'zero_share_positive_targets_mean':float(np.mean(zero_slots)) if zero_slots else None,
            'fees_and_slippage_usd':fee_plus_slip,'annual_abs_trade_notional_over_daily_nav':turn,
            'conventional_one_way_half_abs_turnover':turn/2 if turn is not None else None,
            'avg_all_receivables_nav':float(np.mean([float(D(r['receivables'])/D(r['equity'])) for r in curve])) if curve else None,
            'final_unpaid_fixed_merger_claim_usd':str(sum((D(e['amount']) for e in account['events'] if e['kind']=='cash_merger_entitlement'),D(0))),
            'rounding_scope':'Decision NAV frozen from actual path;intended target loss before fees/settlement;not an additive causal P&L attribution'}
        if a['metrics']:
            spy=lookup['SPY',a['cost'],a['assumption_case']]['metrics'];m=a['metrics']
            a['cagr_excess_spy']=m['cagr']-spy['cagr'];a['seen_2026_excess_spy']=m['seen_2026_holdout_return']-spy['seen_2026_holdout_return']
            a['economic_conditions_pass']=a['cagr_excess_spy']>0 and m['max_drawdown']<=.35 and a['seen_2026_excess_spy']>0
            entry.update(cagr_excess_spy=a['cagr_excess_spy'],seen_2026_excess_spy=a['seen_2026_excess_spy'])
        else:a['economic_conditions_pass']=None
        a['paper_admitted']=False;diagnostics.append(entry)
    decision={}
    for name in ['EQ','EQ_M12']:
        rows=[a for a in summary['accounts'] if a['strategy']==name]
        decision[name]={'status':'REJECTED_FULL_WINDOW_RETURN','all_eight_or_four_scenarios_complete':all(a['full_window'] for a in rows),
            'scenarios':len(rows),'both_costs_under_both_claim_assumptions_fail_full_excess':all(a['cagr_excess_spy']<0 for a in rows),
            'quarterly_growth_not_alpha_proven':True,'paper_admitted':False}
    base=lambda n:lookup[n,'standard','standard']['metrics']
    decision['combination_increment']={'cagr_EQ_M12_minus_EQ':base('EQ_M12')['cagr']-base('EQ')['cagr'],
        'cagr_EQ_M12_minus_M12_common':base('EQ_M12')['cagr']-base('M12_common')['cagr'],
        'equal_common_full_return':'UNKNOWN_PARA_LIFECYCLE','new_candidate_count':2,
        'data_scope':'2022fixed historical cohort;45monthly common masks;not rolling all-market PIT'}
    summary.update(decision=decision,analysis_at_utc=datetime.now(timezone.utc).isoformat(),seen_history=True,
        first_attempt_accounts=40,second_attempt_accounts=40,distinct_scenarios=40,
        complete_final_scenarios=sum(a['full_window'] for a in summary['accounts']),
        limitations=['equal_common remains incomplete at PARA2025-08-07;unknown is not zero',
            '2026 holdout is already-seen history','No new native broker execution parity','No exact academic EarningsSurprise replication'])
    save(HERE/'results_summary.json',summary);save(HERE/'funding_diagnostics.json',{'accounts':diagnostics,'code_sha256':sha(__file__)})
    print(json.dumps(decision,indent=2))


if __name__=='__main__':main()
