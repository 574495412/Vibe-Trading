"""Compare allocation and accounting on the native executed portfolios."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save
from verify import compare

sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap

BATCHES=('hk_allocation_v1','us_allocation_v1','us_allocation_v2',
         'us_accounting_v1','us_accounting_v2','holx_ceiling_v1')
KEY=lambda row:(row['market'],row['policy'],row['cost'],row['claim'])


def monthly(row,count):
    folder=Path(row['run_dir'])
    equity=pd.read_csv(folder/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity
    values=equity.resample('ME').last()
    assert len(values)==count and values.notna().all() and values.gt(0).all()
    returns=values.pct_change(fill_method=None)
    returns.iloc[0]=values.iloc[0]/read(folder/'config.json')['initial_cash']-1
    years=(equity.index[-1]-equity.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row['calendar_cagr'])<1e-10
    return returns,years


def allocation(cases,protocol):
    spec=protocol['uncertainty']
    outcomes=[]
    stats=[]
    gates={}
    for market in ('US','HK'):
        count=len(protocol['source_contracts'][market]['calendar']['decisions'])
        windows={}
        equivalent=True
        for cost in protocol['costs']:
            for policy in ('baseline','inverse_risk'):
                gross,zero=(cases[market,policy,cost,c] for c in ('gross','zero'))
                equivalent &= not compare(gross,zero,('equity.csv',))['differences']
        claims=['zero'] if equivalent else ['zero','gross']
        for cost in protocol['costs']:
            for claim in protocol['claim_scenarios']:
                base,new=(cases[market,policy,cost,claim] for policy in ('baseline','inverse_risk'))
                left,right=(read(Path(row['run_dir'])/'independent_selection_audit.json') for row in (base,new))
                assert len(left)==len(right)==count and left[0]['selected']==right[0]['selected']
                differences=sum(a['selected']!=b['selected'] for a,b in zip(left,right,strict=True))
                risk_targets=pd.read_csv(Path(new['run_dir'])/'artifacts/target_positions.csv',index_col=0)
                cagr=new['calendar_cagr']-base['calendar_cagr']
                dd=new['max_drawdown']-base['max_drawdown']
                replay=new['segments']['replay']['total_return']-base['segments']['replay']['total_return']
                checks=dict(cagr_higher=cagr>0,drawdown_no_worse=dd>=0,replay_return_no_worse=replay>=0)
                outcomes.append(dict(market=market,cost=cost,claim=claim,delta_cagr=cagr,delta_drawdown=dd,delta_replay=replay,
                    economic_passed=all(checks.values()),checks=checks,selection_difference_dates=differences,
                    maximum_desired_stock_weight=float(risk_targets.max().max())))
                if claim not in claims:
                    continue
                ar,years=monthly(new,count)
                br,other=monthly(base,count)
                assert years==other and ar.index.equals(br.index)
                windows[f'inverse_risk_{cost}_{claim}']=ar
                windows[f'baseline_{cost}_{claim}']=br
                for block in [spec['main_months'],*spec['sensitivity_months']]:
                    result=paired_block_bootstrap(ar,br,block_length=block,n_bootstrap=spec['draws'],
                        annualization=count/years,confidence=.95,seed=spec['seed'],family_sizes=(1,spec['local_family']))
                    assert abs(result['cagr_spread']-cagr)<1e-10
                    stats.append(dict(market=market,cost=cost,claim=claim,primary=claim=='zero' and block==6,result=result))
        pd.DataFrame(windows).to_csv(HERE/f'{market.lower()}_monthly_native_returns.csv')
        passed=all(r['economic_passed'] for r in outcomes if r['market']==market)
        intervals=[r['result'] for r in stats if r['primary'] and r['market']==market]
        assert len(intervals)==2
        uncertainty=all(next(i['positive_lower_bound'] for i in r['intervals'] if i['family_size']==4) for r in intervals)
        gates[market]=dict(economic=passed,uncertainty=uncertainty,passed=passed and uncertainty,
                           both_cash_valuation_nav_paths_identical=equivalent)
    return outcomes,stats,gates


def accounting(legacy,current,amendment):
    changes=amendment['changes']
    rows=[]
    for key,row in current.items():
        old=legacy[key]
        artifacts=Path(row['run_dir'])/'artifacts'
        verified=[]
        for event in read(artifacts/'corporate_action_journal.json'):
            if event['symbol'] not in changes or event['kind']!='merger':
                continue
            quantity=event['held_size']
            amt=changes[event['symbol']]['amended']['amount']*quantity
            cash=event.get('known_cash_entitlement')
            right=event.get('contingent_entitlement')
            if cash:
                assert cash['principal_amount']==amt and cash['spendable_cash']==0
                assert cash['payment_date'] is None and not cash['payment_verified']
            else:
                assert event['symbol']=='HOLX.US' and right['cash_entitlement']==amt
                assert right['right_scenario_mark']==0 and right['right_scenario_value']==0
            verified.append(dict(symbol=event['symbol'],quantity=quantity,fixed_cash=amt,
                                 kind='cash_plus_CVR' if right else 'fixed_cash'))
        assert verified,row['key']
        journal=read(artifacts/'cash_account_journal.json')
        assert journal[-1]['unavailable_claims']>=sum(item['fixed_cash'] for item in verified)-1e-8
        rows.append(dict(key=row['key'],old_cagr=old['calendar_cagr'],corrected_cagr=row['calendar_cagr'],
                         old_drawdown=old['max_drawdown'],corrected_drawdown=row['max_drawdown'],
                         recognized_claims=verified,parity=compare(old,row)))
    assert len(rows)==12
    return rows


def main():
    batches={name:read(HERE/'runtime'/name/'verified.json') for name in BATCHES}
    protocol=read(HERE/'protocol.json')
    old={KEY(row):row for row in read(protocol['inputs']['prior_results']['path'])['accounts']}
    allocation_cases={KEY(row):row for name in BATCHES[:3] for row in batches[name]['accounts']}
    assert len(allocation_cases)==16
    for name,row in allocation_cases.items():
        if row['policy']=='baseline':
            assert not compare(old[name],row)['differences'],name
    corrected={KEY(row):row for name in BATCHES[3:5] for row in batches[name]['accounts']}
    repaired=accounting(old,corrected,read(HERE/'runtime/inputs_corrected/amendment.json'))
    (ceiling,)=batches['holx_ceiling_v1']['accounts']
    main=corrected['US','residual','standard','zero']
    main_right,top_right=[
        next(e['contingent_entitlement'] for e in read(Path(row['run_dir'])/'artifacts/corporate_action_journal.json')
             if e['symbol']=='HOLX.US' and e['kind']=='merger')
        for row in (main,ceiling)]
    assert main_right['right_scenario_mark']==0 and top_right['right_scenario_mark']==3
    assert top_right['right_scenario_value']==3*top_right['right_quantity']
    outcomes,stats,gates=allocation(allocation_cases,protocol)
    assert len(outcomes)==8 and sum(r['primary'] for r in stats)==4
    saves=dict(allocation_accounts=list(allocation_cases.values()),accounting_accounts=list(corrected.values()),
               uncertainty=stats,allocation_comparisons=outcomes,gates=gates,
               accounting_comparisons=repaired,ceiling=dict(row=ceiling,entitlement=top_right,
               change_cagr=ceiling['calendar_cagr']-main['calendar_cagr'],parity=compare(main,ceiling)),
               actual_benches=sum(r['actual_benches'] for r in batches.values()),
               attempts=sum(r['attempts'] for r in batches.values()),
               unresolved_attempts=[f for r in batches.values() for f in r['failures']],
               baseline_parity_financial_cases=8,independent_oos=False,broader_goal_complete=False)
    assert saves['actual_benches']==29 and saves['attempts']==30 and len(saves['unresolved_attempts'])==1
    save(HERE/'results.json',saves)
    print('EVALUATED',saves['actual_benches'],'benches',gates,flush=True)


if __name__=='__main__':
    main()
