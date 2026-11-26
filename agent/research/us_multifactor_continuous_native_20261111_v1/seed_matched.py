"""Prepare the frozen equal-NAV fresh-cash reference from native equity only."""
from pathlib import Path
import pandas as pd
from common import HERE, read, save, sha


def main():
    batch=HERE/'runtime/accounts_continuous_v1'
    completion=read(batch/'completion.json')
    assert completion['attempts']==completion['tool_success']==4
    audits=read(batch/'per_account_audits.json')
    seeds={}
    for cost in read(HERE/'protocol.json')['costs']:
        account=next(a for a in audits if a['policy']=='full' and a['cost']==cost)
        assert account['complete'] and account['bench_rows']==1
        path=Path(account['run_dir'])/'artifacts/equity.csv'
        equity=pd.read_csv(path,index_col=0)
        amount=float(equity.loc['2022-12-30','equity'])
        assert amount>0
        seeds[cost]=dict(amount=amount,asof='2022-12-30',source_equity=str(path),source_sha256=sha(path),
                         source_account=account['key'],interpretation='Counterfactual fresh cash, same amount for full and SPY; not release of existing claims')
    path=HERE/'runtime/inputs_matched_later/prepared.json'
    prepared=read(path)
    assert 'capital_by_cost' not in prepared['markets']['US']
    prepared['markets']['US']['capital_by_cost']=seeds
    save(path,prepared)
    save(HERE/'matched_capital_seeds.json',seeds)


if __name__=='__main__':main()
