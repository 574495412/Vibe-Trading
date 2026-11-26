"""Freeze and repair a return-basis input error; preserve prior diagnostics."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from backtest.loaders.next_month_price_labels import next_month_price_returns
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 assert not(HERE/'screen_price_results.json').exists()
 assert '24 passed'in(HERE/'tests_price_labels.log').read_text()
 p=read(HERE/'protocol.json');old=HERE/'runtime_v3';out=HERE/'runtime_price_labels_v1'
 raw=panel(old/'raw.csv');prior=panel(p['inputs']['labels']['path']);dates=raw.index;codes=raw.columns
 upstream=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv'
 price_reference=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv'
 files=[HERE/'correct_labels.py',ROOT/'agent/backtest/loaders/next_month_price_labels.py',ROOT/'agent/tests/test_next_month_price_labels.py',HERE/'tests_price_labels.log',old/'raw.csv',upstream,price_reference]
 files += [Path(x['path'])for x in p['inputs'].values()]
 frozen={str(x):sha(x)for x in files}
 save(HERE/'price_label_addendum.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_corrected_labels_and_analysis=True,
  invalidated_claim='Original protocol/screen mislabeled inherited total-return targets as dividend-excluded price returns;original3diagnostics retained but not acceptance evidence for declared price basis',
  audit_failure=dict(actual_exit_code=1,session_id=25172,first_window_mismatches=68,finite_labels=493,maximum_absolute_difference=.02121795),
  correction='Native actual next-monthend nominal close ratio,no cash distribution addback,complete positive-price holding grid,no known nonordinary crossing;intersect prior label availability mask',
  unchanged='Native factor exposure bytes,source direction-1,lag2,42dates,495stocks,all predictive/dedup gates and conditional25%combination,no account rerun',
  not_independent_oos=True,original_native_factor_analysis_calls=3,planned_corrected_calls=3,files=frozen))
 out.mkdir(exist_ok=False)
 volume=panel(p['inputs']['volume']['path'])
 t=ds.dataset(p['inputs']['nominal']['path']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas();t['date']=pd.to_datetime(t['date'])
 close=t.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=volume.index,columns=codes).rename_axis(columns=None).astype(float)
 mask=pd.DataFrame(False,index=close.index,columns=codes)
 for event in read(p['inputs']['base_config']['path'])['us_corporate_actions']:
  if event['kind']in {'dividend','cash_dividend'}or event['symbol']not in codes:continue
  day=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
  if close.index[0]<=day<=close.index[-1]:mask.at[close.index[close.index.searchsorted(day)],event['symbol']]=True
 prepared=next_month_price_returns(close,dates,event_mask=mask)
 labels=prepared['returns'].where(prior.notna());labels.to_csv(out/'labels.csv');save(out/'windows.json',prepared['windows'])
 total=panel(upstream);price=panel(price_reference);total_match=nominal_match=old_price_mismatches=0;max_difference=0.
 for window in prepared['windows']:
  day=pd.Timestamp(window['decision']);end=pd.Timestamp(window['end']);valid=prior.loc[day].notna()
  expected=total.loc[end]/total.loc[day]-1
  np.testing.assert_allclose(prior.loc[day,valid],expected.loc[valid],atol=1e-10,rtol=1e-12);total_match+=int(valid.sum())
  simple=price.loc[end]/price.loc[day]-1
  difference=(prior.loc[day,valid]-simple.loc[valid]).abs();old_price_mismatches+=int(difference.gt(1e-10).sum());max_difference=max(max_difference,float(difference.max()))
  current=labels.loc[day].notna();np.testing.assert_allclose(labels.loc[day,current],simple.loc[current],atol=1e-10,rtol=1e-12);nominal_match+=int(current.sum())
 save(out/'basis_verification.json',dict(inherited_total_return_cells_verified=total_match,inherited_cells_different_from_nominal_price=old_price_mismatches,max_inherited_price_difference=max_difference,corrected_nominal_price_cells_verified=nominal_match,native_factor_exposures_sha256=sha(old/'raw.csv'),no_new_Registry_calculation=True,return_basis=prepared['return_basis']))
 summaries={};receipts=[]
 for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
  folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
  result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
  receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok',result
  summaries[split]=read(folder/'analysis/ic_summary.json')
 coverage=bool((raw.notna()&labels.notna()).sum(axis=1).ge(50).all())
 gate=coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
 assert all(sha(name)==digest for name,digest in frozen.items())
 save(HERE/'screen_price_results.json',dict(status='native_price_basis_screen_complete',summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=False,conditional_account_admission=bool(gate),actual_corrected_factor_analysis_calls=3,actual_prior_total_return_factor_analysis_calls=3,total_actual_factor_analysis_calls=6,new_accounts=0,new_benches=0,goal_complete=False,independent_OOS=False))
 print('CORRECTED_NATIVE_PRICE_LABEL_SCREEN',summaries,flush=True)
if __name__=='__main__':main()
