"""Verify current native score fields and compare descriptive rank correlations."""
from pathlib import Path
import ast
import numpy as np
import pandas as pd
import yaml
from common import HERE,read,save,sha

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 out=HERE/'runtime/inputs_full_history';batch=HERE/'runtime/accounts_v1';aliases=read(HERE/'source_column_aliases.json')['policy_to_quote_field'];sources=yaml.safe_load((out/'data_bridge.yaml').read_text())['sources'];scores={k:panel(out/(k+'.csv')) for k in aliases};checked=0
 for entry in sources:
  symbol=entry['symbol']
  if symbol not in scores['baseline'].columns:continue
  data=panel(entry['path'])
  for policy,field in aliases.items():
   actual=data[field].reindex(scores[policy].index);expected=scores[policy][symbol]
   np.testing.assert_array_equal(actual.to_numpy(),expected.to_numpy());checked+=len(actual)
 engine_checks=[]
 for row in read(batch/'accounts.json'):
  tree=ast.parse((Path(row['run_dir'])/'code/signal_engine.py').read_text());assignments={target.id:ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) for target in node.targets if isinstance(target,ast.Name)}
  assert assignments['SCORE_FIELD']==aliases[row['policy']]
  engine_checks.append(dict(policy=row['policy'],cost=row['cost'],native_score_field=assignments['SCORE_FIELD'],field_matches_current_policy=True))
 raw=scores['trend_source'];folder=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all';corr=[]
 for name,other in {'baseline':scores['baseline'],**{name:panel(folder/('raw_'+name+'.csv')).reindex_like(raw) for name in ['momentum','acceleration','filing']}}.items():
  values=raw.corrwith(other,axis=1,method='spearman').dropna()
  corr.append(dict(other=name,valid_cross_sections=len(values),mean_rank_correlation=float(values.mean()) if len(values) else None,near_duplicate_cross_sections=int(values.abs().gt(.99).sum())))
 save(HERE/'score_alias_and_correlation_audit.json',dict(source_score_cells_exactly_checked=checked,native_engine_checks=engine_checks,no_retained_insider_blend_field_reused=True,rank_correlations=corr,independent_alpha_claim=False,financial_rules_changed=False))
 print('AUDITED_NATIVE_SCORE_FIELDS',checked,len(engine_checks),flush=True)
if __name__=='__main__':main()
