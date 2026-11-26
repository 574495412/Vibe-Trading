"""Adjudicate the frozen risk blends against native comparable accounts."""
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap


def account_paths():
    return {batch:HERE/'runtime'/batch/'verified.json' for batch in
            ('us_accounts_v2','us_residual_v3','hk_accounts_v2')}


def verify_repair(original, repaired):
    assert original['actual_benches']==16 and repaired['actual_benches']==4
    assert all('UNRESOLVED_MATERIAL_ACTION:CDAY.US:2026-02-04:CASH_MERGER' in r['failure_reason']
               for r in original['failures'])
    assert {row['key'] for row in original['failures']}=={row['key'] for row in repaired['accounts']}
    stage=HERE/'runtime/inputs_v5'
    older=read(HERE/'runtime/inputs_v4/prepared.json')['markets']['US']
    newer=read(stage/'prepared.json')['markets']['US']
    assert {k:v for k,v in older.items() if not k.startswith('base_config')}=={
        k:v for k,v in newer.items() if not k.startswith('base_config')}
    before,after=read(older['base_config']),read(newer['base_config'])
    old_actions,new_actions=before.pop('us_corporate_actions'),after.pop('us_corporate_actions')
    assert before==after and len(old_actions)==len(new_actions)
    (changed,)=tuple((a,b) for a,b in zip(old_actions,new_actions,strict=True) if a!=b)
    amendment=read(stage/'dayforce_amendment.json')
    assert changed==(amendment['previous'],amendment['event'])
    known=[]
    for row in repaired['accounts']:
        folder=Path(row['run_dir'])/'artifacts'
        (entitlement,)=tuple(e for e in read(folder/'known_cash_merger_claims.json') if e['symbol']=='CDAY.US')
        assert entitlement['cash_per_share']==70. and entitlement['principal_amount']==70.*entitlement['parent_quantity']
        assert entitlement['payment_date'] is None and not entitlement['payment_verified']
        assert entitlement['spendable_cash']==0 and entitlement['processing_date']=='2026-02-04'
        assert read(folder/'cash_account_journal.json')[-1]['unavailable_claims']>=entitlement['principal_amount']-1e-8
        known.append(dict(case=row['key'],entitlement=entitlement))
    # The earlier successful cases would have failed upon holding CDAY under
    # the old contract. Check the actual net fill quantity and action journal.
    for row in original['accounts']:
        folder=Path(row['run_dir'])/'artifacts'
        assert not [e for e in read(folder/'corporate_action_journal.json')
                    if e['symbol']=='CDAY.US' and e['kind']!='dividend']
        fills=pd.read_json(folder/'fills.jsonl',lines=True)
        held=fills.loc[fills['symbol'].eq('CDAY.US') & fills['timestamp'].astype(str).str[:10].lt('2026-02-04'),'signed_quantity'].sum()
        assert held==0,(row['key'],held)
    return dict(original_unaffected_accounts=16,repaired_accounts=known,scores_quotes_and_costs_preserved=True,
                one_hour_clock_sensitivity='UNRESOLVED')


def monthly_net(row, expected_months):
    directory=Path(row['run_dir'])
    equity=pd.read_csv(directory/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity
    marks=equity.resample('ME').last()
    assert len(marks)==expected_months and marks.notna().all() and marks.gt(0).all()
    returns=marks.pct_change(fill_method=None)
    returns.iloc[0]=marks.iloc[0]/read(directory/'config.json')['initial_cash']-1
    years=(equity.index[-1]-equity.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row['calendar_cagr'])<1e-10
    return returns,years


def uncertainty(cases, protocol, comparisons):
    spec=protocol['uncertainty']
    main=spec['primary_claim']
    candidate=protocol['economic']['candidate']
    controls=protocol['economic']['control']
    markets={}
    results=[]
    for market in protocol['markets']:
        equity_diff=any('equity.csv' in r['differences'] and r['policy'] in [candidate,*controls]
                        for r in comparisons[market])
        claims=[main,'gross'] if equity_diff else [main]
        markets[market]=dict(primary=main,sensitivity='gross' if equity_diff else 'identical_equity_paths')
        num_months=len(protocol['source_contracts'][market]['calendar']['decisions'])
        series={}
        for claim in claims:
            for cost in protocol['costs']:
                for control in controls:
                    left,right=(cases[market,p,cost,claim] for p in (candidate,control))
                    a,years=monthly_net(left,num_months)
                    b,other_years=monthly_net(right,num_months)
                    assert years==other_years and a.index.equals(b.index)
                    series[f'{candidate}_{cost}_{claim}']=a
                    series[f'{control}_{cost}_{claim}']=b
                    for block in [spec['main_months'],*spec['sensitivity_months']]:
                        result=paired_block_bootstrap(a,b,block_length=block,n_bootstrap=spec['draws'],
                            annualization=len(a)/years,confidence=.95,seed=spec['seed'],family_sizes=(1,spec['comparisons']))
                        assert abs(result['cagr_spread']-(left['calendar_cagr']-right['calendar_cagr']))<1e-10
                        results.append(dict(market=market,cost=cost,claim=claim,candidate=candidate,control=control,
                            primary=claim==main and block==spec['main_months'],result=result))
        pd.DataFrame(series).to_csv(HERE/f'{market.lower()}_monthly_native_returns.csv')
    assert sum(r['primary'] for r in results)==spec['comparisons']==12
    return dict(results=results,by_market=markets,primary_comparisons=12,
                gross_sensitivity_does_not_increase_primary_family=True,independent_oos=False)


def evaluate(cases, protocol, screen, statistics):
    gates={}
    policy=protocol['economic']['candidate']
    pred=protocol['prediction']
    for market in protocol['markets']:
        predictive=[]
        for row in screen['receipts']:
            if row['market']!=market or row['factor'] not in pred['primary']:
                continue
            metrics=row['result']
            checks=dict(ic_mean=metrics['ic_mean']>pred['ic_mean'],ir=metrics['ir']>pred['ir'],
                        positive_ratio=metrics['ic_positive_ratio']>pred['positive_ratio'],
                        count=metrics['ic_count']>=pred['min_count'])
            predictive.append(dict(factor=row['factor'],split=row['split'],checks=checks,passed=all(checks.values())))
        assert len(predictive)==6
        economic=[]
        for cost in protocol['costs']:
            for claim in protocol['claim_scenarios']:
                r=cases[market,policy,cost,claim]
                b=cases[market,'baseline',cost,claim]
                checks={f'cagr_above_{p}':r['calendar_cagr']>cases[market,p,cost,claim]['calendar_cagr']
                        for p in protocol['economic']['control']}
                checks.update(drawdown_no_worse_than_baseline=r['max_drawdown']>=b['max_drawdown'],
                              drawdown_cap=r['max_drawdown']>=-protocol['economic']['maximum_drawdown'],
                              replay_return_above_baseline=r['segments']['replay']['total_return']>b['segments']['replay']['total_return'])
                economic.append(dict(case=r['key'],checks=checks,passed=all(checks.values())))
        primary=[r for r in statistics['results'] if r['market']==market and r['primary']]
        assert len(primary)==6
        local=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==12) for r in primary)
        result=dict(prediction_passed=all(r['passed'] for r in predictive),
                    economic_passed=all(r['passed'] for r in economic),paired_primary_passed=local,
                    predictive_checks=predictive,economic_checks=economic)
        result['joint_passed']=all(result[k] for k in ('prediction_passed','economic_passed','paired_primary_passed'))
        gates[market]=result
    return gates


def claim_audit(cases):
    results=[]
    for (market,policy,cost,claim),row in cases.items():
        if market!='US' or claim!='gross':
            continue
        zero=cases[market,policy,cost,'zero']
        folder=Path(row['run_dir'])/'artifacts'
        actions=read(folder/'corporate_action_journal.json')
        entitlements=[]
        for event in actions:
            if event.get('pay_date') or not event.get('amount'):
                continue
            kind=('fixed_native_principal' if event.get('known_cash_entitlement') or event.get('contingent_entitlement')
                  else 'legacy_unpaid_valuation')
            entitlements.append(dict(symbol=event['symbol'],date=event['date'],kind=event['kind'],treatment=kind,
                amount=event['amount']*event['held_size']))
        results.append(dict(policy=policy,cost=cost,gross_final=row['final_value'],zero_final=zero['final_value'],
            gross_minus_zero_cagr=row['calendar_cagr']-zero['calendar_cagr'],
            gross_terminal_unavailable=read(folder/'cash_account_journal.json')[-1]['unavailable_claims'],
            actions_with_no_payment_date=entitlements))
    return results


def main():
    paths=account_paths()
    verified={name:read(path) for name,path in paths.items()}
    repair=verify_repair(verified['us_accounts_v2'],verified['us_residual_v3'])
    assert verified['hk_accounts_v2']['all_complete'] and verified['hk_accounts_v2']['actual_benches']==20
    batches=list(verified.values())
    cases={(row['market'],row['policy'],row['cost'],row['claim']):row for batch in batches for row in batch['accounts']}
    assert len(cases)==40
    comparisons=defaultdict(list)
    for batch in batches:
        comparisons[batch['market']].extend(batch['claim_comparisons'])
    assert all(len(v)==10 for v in comparisons.values())
    protocol=read(HERE/'protocol.json')
    screen=read(HERE/'screen_summary.json')
    assert len(screen['receipts'])==48
    stats=uncertainty(cases,protocol,comparisons)
    gates=evaluate(cases,protocol,screen,stats)
    save(HERE/'uncertainty.json',stats)
    save(HERE/'gates.json',gates)
    save(HERE/'results.json',dict(accounts=list(cases.values()),gates=gates,dayforce_repair=repair,
        batch_verification={str(path):sha(path) for path in paths.values()},
        claim_comparisons=comparisons,us_claim_sensitivity=claim_audit(cases),
        predictive_receipts=len(screen['receipts']),actual_primary_benches=40,
        preserved_failed_attempts=4,preserved_nonprimary_benches=2,independent_oos=False,
        broader_goal_complete=False,production_eligible=False))
    print('EVALUATED',len(cases),'verified accounts;',len(stats['results']),'interval sets;',
          {k:v['joint_passed'] for k,v in gates.items()},flush=True)


if __name__=='__main__':
    main()
