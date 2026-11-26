"""Freeze distinct source sample/feature-ensemble method before stock predictions."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'protocol.json').exists()
 commit='54355232463878d2eebb91fe0ee5fa7fa1f5976c';paths=['qlib/contrib/model/double_ensemble.py','examples/benchmarks/DoubleEnsemble/workflow_config_doubleensemble_Alpha158.yaml']
 save(HERE/'source_capture_plan.json',dict(before_source_requests=True,commit=commit,paths=paths,new_financial_requests=0))
 (HERE/'references').mkdir();receipts=[]
 for path in paths:
  url=f'https://raw.githubusercontent.com/microsoft/qlib/{commit}/{path}';r=throttled_get(url,host_key='github_raw',min_interval=.5,timeout=40);r.raise_for_status()
  dst=HERE/'references'/Path(path).name;dst.write_bytes(r.content);receipts.append(dict(kind='new_source',url=url,status=r.status_code,path=str(dst),sha256=sha(dst),captured_at=datetime.now(timezone.utc).isoformat()));save(HERE/'source_receipts.json',receipts)
 license=HERE.parent/'qlib_xgboost_source_native_20261113_v1/references/LICENSE.txt';dst=HERE/'references/LICENSE';shutil.copyfile(license,dst)
 receipts.append(dict(kind='pinned_MIT_reuse',source=str(license),path=str(dst),sha256=sha(dst)));save(HERE/'source_receipts.json',receipts)
 source=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
 inputs={str(source/x):sha(source/x)for x in ['features.npz','metadata.json','baseline.csv','labels.csv','label_ends.csv']}
 inputs[str(HERE.parent/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv')]=sha(HERE.parent/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv')
 deps=HERE.parent/'multifactor_50_rd_20261111_v1/runtime/deps';omp=ROOT/'.venv/lib/python3.11/site-packages/sklearn/.dylibs/libomp.dylib'
 depfiles=[deps/'lightgbm/basic.py',deps/'lightgbm/lib/lib_lightgbm.dylib',deps/'lightgbm-4.6.0.dist-info/METADATA',omp]
 assert all(x.is_file()for x in depfiles)
 save(HERE/'dependency_preflight.json',dict(initial_import_exit_code=1,reason='libomp not on dyld path;preexisting sklearn runtime found from original LightGBM receipt',process_only_DYLD_LIBRARY_PATH=str(omp.parent),cached_lightgbm_path=str(deps),expected_version='4.6.0',files={str(x):sha(x)for x in depfiles},new_installs=0,shared_venv_changes=0))
 save(HERE/'protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_real_stock_predictions=True,head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),source_commit=commit,
  method='New source DoubleEnsemble sample reweighting and permutation-based feature selection;not old plain LightGBM/XGB/Ridge retuning',
  source_model=dict(base_model='gbm',loss='mse',num_models=3,enable_sr=True,enable_fs=True,alpha1=1,alpha2=1,bins_sr=10,bins_fs=5,decay=.5,sample_ratios=[.8,.7,.6,.5,.4],sub_weights=[1,1,1],epochs=28,early_stopping_rounds=None),
  tree_parameters=dict(objective='mse',colsample_bytree=.8879,learning_rate=.2,subsample=.8789,lambda_l1=205.6999,lambda_l2=580.9768,max_depth=8,num_leaves=210,num_threads=2,verbosity=-1,seed=0,deterministic=True,force_col_wise=True),
  explicit_adaptations=['Native monthly_model_scores maturity clock and array statistical callback,not Qlib SDK/account','Fixed2022US495,42evaluations,68historicalmonth rows,notCSI300daily2008-2020','Existing native154Alpha158views+4rawprice references;157observed fields,VWAP0allUNKNOWN,not fakeVWAP','Fixed NumPyRandomState0 per fit;selected feature set ordered by original feature list instead of source unordered set','Source num_threads20->2;preexistingLightGBM4.6.0/OpenMP process-localpath;seed/deterministic/force_col_wise explicit','Source statistical sample/feature math retained;full original model paper unread'],
  label_contract='First independently reconcile cached68month split-unit price labels to nominal endpoints on finite cells;known event-crossing masks unchanged; source same-date CSZScoreNorm on eligible labels',
  split=dict(window=24,validation_months=6,minimum_train_months=12,minimum_rows=100,purge_overlap=True),
  gate=dict(ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,all_and_halves=True),
  dedup=dict(mean_abs_pearson_gt=.99,min_dates=20,min_stocks=30),
  no_rescue='No sign,feature-set,regularization,source ratios,rounds,seed,window,threshold,cost or weight changes after stockpredictions;fit/degenerate failure retainsUNKNOWN,not baseline fallback',
  conditional_account='Only if model/predictive/dedup pass: original USD10k fixed495 2023Apr3-2026Sep30 full-window monthlyTop10drop1/adaptive cash/whole/noleverage/excludeallcashdividends,75/25modelblend and same-mask neutral,standard/stress native hypothesis/config/SignalEngine/backtest/link/SQLitebench',
  inputs=inputs,features_path=str(source),dependency_path=str(deps),resources=dict(minimum_free_bytes=1073741824,max_study_bytes=536870912,threads=2),new_market_financial_action_requests=0,independent_OOS=False,goal_complete=False))
 print('DOUBLE_ENSEMBLE_SOURCE_FROZEN',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
