"""Exact default-mode and known-principal equivalence from actual native runs."""
from pathlib import Path
import pandas as pd
import yaml
from common import HERE,read,save,sha

FILES=['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']

def main():
    base=HERE/'runtime';main=read(base/'accounts_v1/verified.json');controls=read(base/'default_controls_v1/verified.json');preflight=read(base/'preflight_v2/verified_preflight.json');gross=read(base/'legacy_gross_controls_v1/verified.json');checks=[]
    def compare(a,b,names,scope):
        for name in names:
            p=Path(a['run_dir'])/'artifacts'/name;q=Path(b['run_dir'])/'artifacts'/name;assert p.read_bytes()==q.read_bytes(),(scope,a['key'],name);checks.append(dict(scope=scope,key=a['key'],file=name,left=str(p),right=str(q),sha256=sha(p),byte_equal=True))
    for r in controls['accounts']:compare(r,next(a for a in preflight['completed'] if a['key']==r['key']),FILES,'new_owner_default_vs_old_owner_default')
    for r in gross['accounts']:compare(r,next(a for a in main['accounts'] if a['policy']==r['policy'] and a['cost']=='standard' and a['claim']=='zero'),FILES[:-1],'known_principal_zero_vs_legacy_gross_financial_path')
    for policy in read(HERE/'protocol.json')['markets']['US']['policies']:
        for cost in ['standard','stress']:
            a=next(r for r in main['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='gross');b=next(r for r in main['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='zero');compare(a,b,FILES,'known_principal_gross_vs_zero')
    assert len(checks)==112
    a=read(base/'inputs_v4/prepared.json')['markets']['US'];b=read(base/'inputs_v5/prepared.json')['markets']['US'];aa=yaml.safe_load(Path(a['bridge']).read_text())['sources'];bb=yaml.safe_load(Path(b['bridge']).read_text())['sources'];assert len(aa)==len(bb)==503;cells=0
    for x,y in zip(aa,bb,strict=True):
        assert x['symbol']==y['symbol'];left=pd.read_csv(x['path'],index_col=0,parse_dates=True);right=pd.read_csv(y['path'],index_col=0,parse_dates=True)
        if left.empty:assert right.loc['2023-12-29':].empty;continue
        actual=right.reindex(left.index);pd.testing.assert_frame_equal(left,actual);assert left.equals(actual);cells+=int(left.size)
    save(HERE/'financial_parity.json',dict(checks=checks,default_financial_file_checks=30,known_principal_vs_legacy_gross_checks=10,gross_zero_file_checks=72,loading_clock_shared_numeric_cells_checked=cells,loading_clock_shared_numeric_values_exact=True,conditional_cash_principal_not_a_new_alpha=True,corporate_action_metadata_intentionally_differs_for_enabled_contract=True))
    print('FINANCIAL_PARITY',len(checks),'byte checks',cells,'shared input cells',flush=True)

if __name__=='__main__':main()
