"""Summarize charged native fill fees;no zero-cost counterfactual account."""
import json
from pathlib import Path
from common import HERE,read,save

def main():
 result=read(HERE/'results.json');records=[]
 for a in result['accounts']:
  run=Path(a['run_dir']);cfg=read(run/'config.json');fills=[json.loads(s) for s in (run/'artifacts/fills.jsonl').read_text().splitlines()]
  minimum=cfg['us_minimum_fee'];rate=cfg['us_commission'];n_min=0;fill_fees=0.
  for f in fills:
   expected=max(minimum,abs(f['signed_quantity'])*f['execution_price']*rate)
   assert abs(f['fee']-expected)<1e-7
   n_min+=abs(f['fee']-minimum)<1e-7;fill_fees+=f['fee']
  residual=a['fees']-fill_fees;assert residual>=-1e-7
  records.append(dict(policy=a['policy'],cost=a['cost'],native_fill_count=len(fills),fills_at_minimum_fee=n_min,fill_fees=fill_fees,other_native_action_fees=max(0.,residual),total_native_fees=a['fees'],modeled_slippage=a['modeled_slippage'],two_sided_notional=a['two_sided_notional'],commission_basis='notional',commission_rate=rate,minimum_fee=minimum,initial_capital=cfg['initial_cash'],fees_fraction_of_initial_capital=a['fees']/cfg['initial_cash']))
 save(HERE/'cost_burden.json',dict(records=records,no_alternative_account_computed=True,stress_changes_funding_and_quantity_paths=True,fee_burden_is_not_complete_return_causal_attribution=True))
 print('VERIFIED_NATIVE_FILL_COSTS',len(records),'accounts')
if __name__=='__main__':main()
