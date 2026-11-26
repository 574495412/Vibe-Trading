"""Native input/Registry/factor_analysis lifecycle, supporting source audit only."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,sqlite3,math
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from backtest.loaders.monthly_dollar_volume import lagged_monthly_dollar_volume
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 p=read(HERE/'protocol.json');assert not(HERE/'screen_results.json').exists()
 for row in p['inputs'].values():assert sha(row['path'])==row['sha256'],row['path']
 assert '18 passed' in(HERE/'tests_final.log').read_text()
 paths={k:Path(v['path'])for k,v in p['inputs'].items()}
 catalog=read(paths['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
 virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
 real=[n for n in names if n not in virtual and Path(n).is_file()]
 for study,path in [('market_leverage','market_leverage_source_native_20261114_v1/runtime/analysis/raw.csv'),('operating','operating_indicators_source_native_20261114_v1/runtime/analysis/raw.csv'),('capex','capex_growth_source_native_20261114_v1/runtime/analysis/raw.csv')]:
  q=HERE.parent/path
  if q.is_file():real.append(str(q))
 real=sorted(set(real));bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=bundle.parent/'baseline.csv'
 owners=[ROOT/x for x in ['agent/backtest/loaders/monthly_dollar_volume.py','agent/src/factors/zoo/core/neg_dollar_volume_lag2.py','agent/tests/test_monthly_dollar_volume.py','agent/tests/factors/test_core_registry.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
 owners += [HERE/'prepare_v3.py',HERE/'tests_final.log',HERE/'protocol.json',HERE/'source_receipts.json']
 frozen={str(x):sha(x)for x in owners+[Path(x)for x in real]+[bundle,axes]}
 save(HERE/'implementation_freeze_v3.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_features=True,owner_and_peer_hashes=frozen,input_hashes=p['inputs']))
 out=HERE/'runtime_v3';out.mkdir(exist_ok=False)
 baseline=panel(paths['baseline']);labels=panel(paths['labels']);dates=baseline.index;codes=baseline.columns
 assert len(dates)==42 and len(codes)==495 and dates.equals(labels.index)and codes.equals(labels.columns)
 volume=panel(paths['volume']).reindex(columns=codes)
 table=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas()
 table['date']=pd.to_datetime(table['date'])
 close=table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=volume.index,columns=codes).rename_axis(columns=None).astype(float)
 event_mask=pd.DataFrame(False,index=close.index,columns=codes)
 for event in read(paths['base_config'])['us_corporate_actions']:
  if event['kind']in {'dividend','cash_dividend'}or event['symbol']not in codes:continue
  date=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
  if close.index[0]<=date<=close.index[-1]:event_mask.at[close.index[close.index.searchsorted(date)],event['symbol']]=True
 prepared=lagged_monthly_dollar_volume(close,volume,dates,event_mask=event_mask)
 amount=prepared['lagged_dollar_volume'];checks=unknown=0;max_relative_error=0.
 for day in dates:
  source=day.to_period('M')-2;idx=volume.index[volume.index.to_period('M')==source]
  for symbol in codes:
   x=volume.loc[idx,symbol].to_numpy();z=close.loc[idx,symbol].to_numpy();a=amount.at[day,symbol]
   good=np.isfinite(x).all()and np.isfinite(z).all()and(x>0).all()and(z>0).all()and not event_mask.loc[idx,symbol].any()
   if good:
    expected=math.fsum(map(float,x))*float(z[-1]);relative=abs(a-expected)/abs(expected);assert relative<=len(x)*np.finfo(float).eps,(day,symbol,a,expected);max_relative_error=max(max_relative_error,relative);checks+=1
   else:assert pd.isna(a);unknown+=1
 pivot=pd.Timestamp('2024-12-31');future_price=close.copy();future_volume=volume.copy()
 future_price.loc[future_price.index>pivot]*=11;future_volume.loc[future_volume.index>pivot]*=13
 altered=lagged_monthly_dollar_volume(future_price,future_volume,dates[dates<=pivot],event_mask=event_mask)['lagged_dollar_volume']
 prefix=lagged_monthly_dollar_volume(close.loc[:pivot],volume.loc[:pivot],dates[dates<=pivot],event_mask=event_mask.loc[:pivot])['lagged_dollar_volume']
 pd.testing.assert_frame_equal(amount.loc[:pivot],altered,check_exact=True);pd.testing.assert_frame_equal(amount.loc[:pivot],prefix,check_exact=True)
 registry=Registry();meta=registry.get(p['factor_id']).meta;save(out/'metadata.json',meta)
 raw=registry.compute(p['factor_id'],{'close':close.reindex(dates),'monthly_dollar_volume_lag2':amount}).where(baseline.notna())
 amount.to_csv(out/'monthly_dollar_volume_lag2.csv');raw.to_csv(out/'raw.csv')
 save(out/'input_verification.json',dict(coverage=prepared['coverage'],independent_formula_cells=checks,unknown_cells=unknown,max_relative_formula_roundoff=max_relative_error,sum_roundoff_bound='n*float_epsilon',future_perturbation_exact=True,actual_prefix_exact=True,known_nonordinary_event_cells=int(event_mask.sum().sum()),new_market_or_action_requests=0))
 compared=[];skipped=[]
 def peers():
  for n in real:yield n,panel(n)
  axis=panel(axes)
  with np.load(bundle)as archive:
   for n in virtual:yield n,pd.DataFrame(archive[n.split(':',1)[1]],index=axis.index,columns=axis.columns)
 for name,f in peers():
  if not f.index.is_unique:skipped.append(dict(peer=name,reason='duplicate dates'));continue
  f=f.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
  common=(raw.notna()&f.notna()).sum(axis=1);corr=raw.corrwith(f,axis=1,method='pearson').where(common>=30).dropna()
  if len(corr)<20:skipped.append(dict(peer=name,reason='fewer than20 dates with30 stocks'));continue
  compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
 compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(x['mean_abs_pearson']>.99 for x in compared)
 save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Frozen available real peers and cachedAlpha158,not fullRegistry'))
 store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.sdm_register_tool import SdmRegisterTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.strategy_store._shared import get_store
 assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
 registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source_url'],source_paper=p['source_paper'],formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],intended_use='Frozen source negative lag2 dollarvolume hypothesis',limitations=';'.join(p['source_differences'])))
 save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
 coverage=bool(raw.notna().sum(axis=1).ge(50).all());summaries={};receipts=[]
 if coverage:
  for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
   folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
   r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
   receipts.append(dict(split=split,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
   summaries[split]=read(folder/'analysis/ic_summary.json')
 gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
 if not(gate and not duplicate):
  r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='Frozen lag2 dollarvolume predictive/coverage/dedup gate failed;no sign/lag/window rescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
 with sqlite3.connect(store/'strategy_store.db')as db:
  assert db.execute('SELECT count(*) FROM bench_history').fetchone()[0]==0
 for name,h in frozen.items():assert sha(name)==h,name
 save(HERE/'screen_results.json',dict(status='native_factor_screen_complete',summaries=summaries,input_coverage_gate=coverage,minimum_stocks_per_date=int(raw.notna().sum(axis=1).min()),maximum_stocks_per_date=int(raw.notna().sum(axis=1).max()),predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),new_accounts=0,new_benches=0,independent_OOS=False,goal_complete=False))
 print('NATIVE_DOLLAR_VOLUME_SCREEN',summaries,'duplicate',duplicate,flush=True)
if __name__=='__main__':main()
