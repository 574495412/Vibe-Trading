"""Source daily-contract admission before new daily features or predictions."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'protocol.json').exists()
    commit='54355232463878d2eebb91fe0ee5fa7fa1f5976c';paths=['examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml','qlib/contrib/model/gbdt.py']
    save(HERE/'source_capture_plan.json',dict(before_source_requests=True,commit=commit,paths=paths,financial_data_requests=0))
    (HERE/'references').mkdir();receipts=[]
    for path in paths:
        url=f'https://raw.githubusercontent.com/microsoft/qlib/{commit}/{path}';r=throttled_get(url,host_key='github_raw',min_interval=.5,timeout=40);r.raise_for_status()
        dst=HERE/'references'/Path(path).name;dst.write_bytes(r.content);receipts.append(dict(kind='new_source',url=url,status=r.status_code,path=str(dst),sha256=sha(dst)));save(HERE/'source_receipts.json',receipts)
    ref=HERE.parent/'qlib_xgboost_source_native_20261113_v1/references'
    for a,b in [('handler.py.txt','handler.py'),('loader.py.txt','loader.py'),('LICENSE.txt','LICENSE')]:
        dst=HERE/'references'/b;shutil.copyfile(ref/a,dst);receipts.append(dict(kind='pinned_source_reuse',source=str(ref/a),path=str(dst),sha256=sha(dst)))
    save(HERE/'source_receipts.json',receipts)
    parent=HERE.parent/'qlib_xgboost_source_native_20261113_v1'
    original=json.loads((parent/'protocol.json').read_text())
    inputs={str(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'/x):sha(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'/x)for x in ['price.csv','nonordinary.csv']}
    more=[HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet',HERE.parent/'github_candidates_data_20261110_v2/runtime/restored_volume_v1/volume.csv']
    more += [parent/'runtime/features'/x for x in ['baseline.csv','features.npz','metadata.json']]
    inputs.update({str(x):sha(x)for x in more})
    save(HERE/'protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),before_new_daily_features_or_predictions=True,source_commit=commit,
        hypothesis='Source daily training on true session observations,sourceclose[t+2]/close[t+1]-1 label;distinct prospectively frozen source-cadence calibration,old monthly/DoubleEnsemble failures retained',
        input_contract='Native daily Alpha158 uses exactly existing154Registryviews+4rawprice references;VWAP remainsUNKNOWN. NominalOHLCscaled to causalprice unit,known nonordinary masks and complete source windows retained',
        eligibility='As-of daily eligibility carries only latest completed historicallycachedmonthly baseline qualification;before first known month remainsfalse,never backfill future monthly eligibility',
        label_contract='Source startlag1/endlag2 XNYS closes;complete positive price path and no known nonordinary crossing;future missing quotesUNKNOWN,never0;cashdividendsexcluded',
        precision='Native feature computation float64;daily storage float32 before statisticalmodel as explicit precision adaptation,retain float64 labels;independently compare cast monthly endpoints to old monthly cache',
        statistical_model=dict(objective='mse',colsample_bytree=.8879,learning_rate=.2,subsample=.8789,lambda_l1=205.6999,lambda_l2=580.9768,max_depth=8,num_leaves=210,num_threads=2,verbosity=-1,seed=0,deterministic=True,force_col_wise=True,num_boost_round=1000,early_stopping_rounds=50),
        learning_plan='Native chronological session split using24prior calendar months,train18/valid6,no current-month observations;source dailyCSZScoreNorm.42monthly refits,between-refit daily predictions;source2-session target maturity and validation-boundary purge mandatory',
        conditional_account='After actual native predictive/dedup gates:originalUSD10k/fixedUS495/2023Apr3-2026Sep30/cashwhole/noleverage/no cashdividends/originalstandardandstresscosts. Source dailyTop10drop1 with originaladaptive budget carriedmonthly;same dailycadence/budget/mask baselinecontrol required,old monthlybaseline separate reference. No account result before hypothesis/config/SignalEngine/backtest/link/SQLitebench',
        predictive_gate=dict(ic_gt=.03,ir_gt=.5,positive_ratio_gt=.55,full_and_halves_required=True,min_daily_stocks=50),
        no_rescue='No source statistics/sign/rounds/regularization/targetlag/label/feature or gate/cost/holding changes after daily predictions;no failed-model fallback;separate daily-cohort from old monthlycohort',
        known_differences=['FixedUS495 public current-vintage data,not originalCSI300daily2008-2020','Original154localRegistryoperations/gap rules,not upstream expression engine exactreplication','VWAP0unknown,source first-seen/security continuity/event completeness uncertified','Local rollingmonthlyrefits and24monthtrain/validwindow,not original7yeartrain2yearvalid','CachedLightGBM4.6.0/OpenMP,threads2/seed0/deterministic/forcecolwise,not originalenvironment'],
        inputs=inputs,resources=dict(minimum_free_bytes=1073741824,maximum_study_bytes=1342177280,threads=2),new_financial_action_or_dividend_requests=0,goal_complete=False,independent_OOS=False))
    print('DAILY_SOURCE_CONTRACT_FROZEN',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
