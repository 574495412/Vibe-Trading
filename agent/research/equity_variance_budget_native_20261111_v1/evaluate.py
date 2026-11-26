"""Evaluate the frozen budgets with paired native monthly paths."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from common import HERE,ROOT,read,save
from verify import compare

sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap

PRIMARY={'US_early':'us_early_v1','US_recent':'us_recent_v1','HK':'hk_v1'}
MATCHED={cohort:f'matched_{cohort}_v1' for cohort in PRIMARY}
BATCHES=list(PRIMARY.values())+list(MATCHED.values())
KEY=lambda row:(row['cohort'],row['policy'],row['cost'],row['claim'])


def series(row,count):
    out=Path(row['run_dir'])
    equity=pd.read_csv(out/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity
    month=equity.resample('ME').last()
    assert len(month)==count and month.notna().all() and month.gt(0).all()
    returns=month.pct_change(fill_method=None)
    returns.iloc[0]=month.iloc[0]/read(out/'config.json')['initial_cash']-1
    years=(equity.index[-1]-equity.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row['calendar_cagr'])<1e-10
    return returns,years


def comparisons(protocol,cases):
    checks=[]
    results=[]
    gates={}
    settings=protocol['uncertainty']
    family=settings['local_comparisons']
    for cohort,rules in protocol['cohorts'].items():
        monthly={}
        claim_parity=all(not compare(cases[cohort,policy,cost,'gross'],cases[cohort,policy,cost,'zero'],('equity.csv',))['different']
                         for policy in rules['policies'] for cost in protocol['costs'])
        for cost in protocol['costs']:
            for claim in protocol['claim_scenarios']:
                candidate=cases[cohort,'adaptive',cost,claim]
                for control in protocol['economic']['controls']:
                    base=cases[cohort,control,cost,claim]
                    a,b=(read(Path(r['run_dir'])/'independent_selection_audit.json') for r in (candidate,base))
                    assert len(a)==len(b)==rules['decisions'] and a[0]['selected']==b[0]['selected']
                    cagr=candidate['calendar_cagr']-base['calendar_cagr']
                    drawdown=candidate['max_drawdown']-base['max_drawdown']
                    checks.append(dict(cohort=cohort,cost=cost,claim=claim,control=control,delta_cagr=cagr,delta_drawdown=drawdown,
                        delta_realized_exposure=candidate['average_gross_exposure']-base['average_gross_exposure'],
                        selected_set_differences=sum(x['selected']!=y['selected'] for x,y in zip(a,b,strict=True)),
                        economic_pass=cagr>0 and drawdown>=0))
                    if claim!='zero' and claim_parity:
                        continue
                    r,years=series(candidate,rules['decisions'])
                    s,other=series(base,rules['decisions'])
                    assert years==other and r.index.equals(s.index)
                    monthly[f'adaptive_{cost}_{claim}']=r
                    monthly[f'{control}_{cost}_{claim}']=s
                    for block in [settings['main_months'],*settings['sensitivity_months']]:
                        item=paired_block_bootstrap(r,s,block_length=block,n_bootstrap=settings['draws'],
                            annualization=len(r)/years,confidence=.95,seed=settings['seed'],family_sizes=(1,family))
                        assert abs(item['cagr_spread']-cagr)<1e-10
                        results.append(dict(cohort=cohort,cost=cost,claim=claim,control=control,
                            primary=claim=='zero' and block==settings['main_months'],result=item))
        pd.DataFrame(monthly).to_csv(HERE/f'{cohort}_monthly_native_returns.csv')
        economic=all(row['economic_pass'] for row in checks if row['cohort']==cohort)
        main=[row for row in results if row['cohort']==cohort and row['primary']]
        assert len(main)==4
        uncertainty=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==family)
                        for r in main)
        gates[cohort]=dict(economic=economic,uncertainty=uncertainty,passed=economic and uncertainty,
                          cash_scenario_nav_identical=claim_parity)
    assert sum(r['primary'] for r in results)==family
    return checks,results,gates


def main():
    records={name:read(HERE/'runtime'/name/'verified.json') for name in BATCHES}
    assert all(not r['failures'] for r in records.values())
    protocol=read(HERE/'protocol.json')
    cases={KEY(row):row for b in PRIMARY.values() for row in records[b]['accounts']}
    assert len(cases)==36
    parity=[c for name in PRIMARY.values() for c in records[name]['full_control_comparisons']]
    assert len(parity)==12 and all(not c['different'] for c in parity)
    checks,uncertainty,gates=comparisons(protocol,cases)
    matched=[]
    for cohort,batch in MATCHED.items():
        (row,)=records[batch]['accounts']
        adaptive=cases[cohort,'adaptive','standard','zero']
        scope=read(HERE/'runtime'/f'inputs_matched_{cohort}/scope.json')
        assert scope['eligible_for_primary_or_promotion'] is False
        matched.append(dict(cohort=cohort,row=row,scope=scope,
            adaptive_minus_matched_cagr=adaptive['calendar_cagr']-row['calendar_cagr'],
            adaptive_minus_matched_drawdown=adaptive['max_drawdown']-row['max_drawdown'],
            adaptive_minus_matched_exposure=adaptive['average_gross_exposure']-row['average_gross_exposure']))
    save(HERE/'results.json',dict(accounts=list(cases.values()),primary_accounts=36,matched_diagnostics=matched,
        economic_comparisons=checks,uncertainty=uncertainty,gates=gates,full_financial_parity=parity,
        actual_benches=sum(r['actual_benches'] for r in records.values()),
        independent_oos=False,broader_goal_complete=False,production_eligible=False))
    print('EVALUATED',len(cases),'primary accounts',len(uncertainty),'interval sets',gates)


if __name__=='__main__':
    main()
