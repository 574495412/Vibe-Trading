"""Native grouped statistical fitting and diagnostics; no account simulation."""
from datetime import datetime,timezone
from pathlib import Path
import ast,hashlib,json,os,shutil,zlib
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
from src.factors.registry import Registry
from src.quantlib.pairwise_rank_learning import rank_training_queries,FrozenPairwiseRanker,frozen_rank_scores
from src.quantlib.annual_forest import array_digest
from backtest.loaders.cboe_term_structure import vix_term_structure_at_open

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def load_inputs():
    source=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    for p,h in read(source.parents[1]/'feature_preparation_receipt.json')['outputs'].items():assert sha(p)==h,p
    meta=read(source/'metadata.json');baseline=panel(source/'baseline.csv');labels=panel(source/'labels.csv')
    ends=pd.to_datetime(panel(source/'label_ends.csv').iloc[:,0]);dates=pd.DatetimeIndex(meta['evaluations'])
    with np.load(source/'features.npz')as a:features={n:pd.DataFrame(a[n],index=baseline.index,columns=baseline.columns)for n in meta['feature_names']}
    assert len(features)==158 and baseline.shape==(68,495)and len(dates)==42
    term=HERE.parent/'vix_term_structure_native_20261115_v1';sources=[]
    for n in ['VIX','VIX3M']:
        path=term/'references'/(n+'_History.csv');r=next(r for r in read(term/'source_receipts.json')if r['path']==str(path))
        assert sha(path)==r['sha256'];sources.append(dict(index_id=n,body=path.read_bytes(),source_url=r['url'],source_sha256=r['sha256']))
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2027-12-31');grid=cal.sessions_in_range(baseline.index[0],baseline.index[-1])
    state=vix_term_structure_at_open(*sources,grid)['data'].reindex(baseline.index);assert state.known.all()
    for name,column in [('macro_vix_previous_close','spot_close'),('macro_vix3m_spot_ratio','ratio')]:
        features[name]=pd.DataFrame(np.repeat(state[column].to_numpy()[:,None],495,axis=1),index=baseline.index,columns=baseline.columns)
    shared=HERE.parent/'share_issuance_source_native_20261115_v1/runtime'
    features['core_neg_share_issuance_1y']=Registry().compute('core_neg_share_issuance_1y',{
        'fund:share_issue_older':panel(shared/'older.csv').reindex(baseline.index),
        'fund:share_issue_newer':panel(shared/'newer.csv').reindex(baseline.index)})
    assert len(features)==161
    return features,baseline,labels,ends,dates,state

def main():
    assert not(HERE/'implementation_freeze.json').exists()and not(HERE/'runtime').exists()
    assert 'passed'in(HERE/'tests.log').read_text()and 'failed'not in(HERE/'tests.log').read_text()
    term=read(HERE.parent/'vix_term_structure_native_20261115_v1/protocol.json')
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for p,h in original['original14financial_files_exact'].items():assert sha(p)==h
    base=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    files=list(base.glob('*'))+[HERE.parent/'share_issuance_source_native_20261115_v1/runtime'/n for n in ['older.csv','newer.csv']]
    files += [HERE.parent/'vix_term_structure_native_20261115_v1/references'/(n+'_History.csv')for n in ['VIX','VIX3M']]
    files += [HERE/'source_receipts.json',HERE/'tests.log']+list((HERE/'references').glob('*.*'))
    files += [Path(run)/n for run in term['baseline_runs'].values()for n in ['config.json','code/signal_engine.py','data_bridge.yaml']]
    owners=[ROOT/n for n in ['agent/src/quantlib/pairwise_rank_learning.py','agent/src/quantlib/pairwise_rank_learning.md','agent/src/quantlib/factor_learning.py','agent/backtest/loaders/cboe_term_structure.py','agent/src/factors/zoo/core/neg_share_issuance_1y.py','agent/backtest/loaders/local_loader.py','agent/backtest/engines/base.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/global_equity.py','agent/src/tools/backtest_tool.py','agent/src/tools/factor_analysis_tool.py','agent/src/skills/strategy-dev-manager/SKILL.md']]+list(HERE.glob('*.py'))
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',source_url='https://arxiv.org/abs/2012.07149v1',
        hypothesis='Direct monthly pairwise stock ranking with observed macro context and reported issuance may improve complete unlevered native account performance',
        source_differences=['Alpha158+2Cboe+1reportedissuance replaces22source momentum inputs','24m mature/6validation training history differs from source long CRSP history','CPUhistXGBoost2.1.4/Hyperopt0.2.7seed0/average-rank grades','LongonlyTop10drop1/adaptive budget replaces100long100short/15%volscaling/Tbill','Fit once at initial2023Mar31;frozen for entire42monthly decisions'],
        acceptance='Complete strategy contract:valid causal inputs/nonduplicate score/actual standard and stress native accounts;netcalendarCAGR>=.50 and maxDD<=.25. IC and groups are diagnostics,not standalone factor promotion. Declared before fitting;retain prior sourcefactor/model failures.',
        no_rescue='No changes to sign/features/grid/trials/weights/clock/fees/holding after outcomes;no later refits;no fallback for failed models',
        news_scope='Existing FOMC/EPU/GPR/issuertext native failures preserved. Continuous pre2023training news and genuine market-consensus history absent;no neutral fill or claim of new news input in this model.',
        baseline_runs=term['baseline_runs'],original_financial_hashes={cost:{str(Path(name).relative_to(run)):h for name,h in original['original14financial_files_exact'].items()if Path(name).is_relative_to(Path(run))}for cost,run in term['baseline_runs'].items()},monthly=term['monthly'],costs=['standard','stress'],
        policies=dict(control='Original baseline unchanged',masked='Original baseline on exact ranker availability mask',ranker='Direct frozen pairwise scores'),
        rule='Original monthlyTop10drop1/adaptivebudget/whole-share/nativecashsettlement/allcashdividendsexcluded;only stock score changes',
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False)
    save(HERE/'protocol.json',p);owners.append(HERE/'protocol.json')
    frozen=dict(frozen_at=p['frozen_at'],before_features_search_scores_accounts=True,owner_hashes={str(x):sha(x)for x in owners},input_hashes={str(x):sha(x)for x in files if x.is_file()})
    save(HERE/'implementation_freeze.json',frozen)
    features,baseline,labels,ends,dates,state=load_inputs()
    out=HERE/'runtime';out.mkdir();state.to_csv(out/'macro_states.csv')
    packed=rank_training_queries(features,baseline,labels,ends,dates[0],stock_feature_count=158)
    for role in ['train','valid']:
        np.savez_compressed(out/(role+'.npz'),**{k:packed[role][k]for k in ['x','y','groups']})
        save(out/(role+'_rows.json'),packed[role]['rows'])
    save(out/'training_record.json',packed['record'])
    # Actual future perturbation and truncated construction, before fitting.
    changed={n:f.copy()for n,f in features.items()}
    for f in changed.values():f.loc[f.index>=dates[0]]*=999
    altered=labels.copy();altered.loc[ends>dates[0]]*=-999
    future=rank_training_queries(changed,baseline,altered,ends,dates[0],stock_feature_count=158)
    prefix=rank_training_queries({n:f.loc[:dates[0]]for n,f in features.items()},baseline.loc[:dates[0]],labels.loc[:dates[0]],ends.loc[:dates[0]],dates[0],stock_feature_count=158)
    for q in [future,prefix]:assert q['record']==packed['record']
    save(out/'training_prefix_verification.json',dict(actual_future_mutation_and_truncation_exact=True,asof=str(dates[0].date()),train_months=len(packed['train']['groups']),valid_months=len(packed['valid']['groups']),rows=len(packed['train']['y'])+len(packed['valid']['y'])))
    folder=out/'trials';folder.mkdir();trials=[]
    def persist(i,raw,row,pred):
        assert shutil.disk_usage(HERE).free>1024**3
        path=folder/f'{i:02d}.model.json.z';path.write_bytes(zlib.compress(raw,9));np.savez_compressed(folder/f'{i:02d}.valid.npz',prediction=pred)
        trials.append(dict(row,model_path=str(path),model_sha256=sha(path),raw_sha256=hashlib.sha256(raw).hexdigest()));save(out/'fit_records.json',trials)
        print('PAIRWISE_NATIVE_TRIAL',i,row['rounds'],row['validation_ndcg'],flush=True)
    model=FrozenPairwiseRanker(list(features)).fit(packed,on_trial=persist)
    save(out/'search_record.json',model.search_record)
    result=frozen_rank_scores(model,features,baseline,dates,stock_feature_count=158);scores=result['scores'];scores.to_csv(out/'scores.csv');save(out/'inference_records.json',result['records'])
    for day in [dates[0],dates[21],dates[-1]]:
        known=scores.loc[day].notna().to_numpy();x=np.column_stack([f.loc[day].to_numpy()for f in features.values()])[known]
        np.savez_compressed(out/(str(day.date())+'.live.npz'),x=x,prediction=model.predict(x))
    # Actual inference through future-changed and truncated feature histories.
    for cutoff in [dates[0],dates[21],dates[-1]]:
        short=dates[dates<=cutoff];changed={n:f.copy()for n,f in features.items()}
        for f in changed.values():f.loc[f.index>cutoff]*=-123
        for fs,b in [(changed,baseline),({n:f.loc[:cutoff]for n,f in features.items()},baseline.loc[:cutoff])]:
            got=frozen_rank_scores(model,fs,b,short,stock_feature_count=158)['scores'];pd.testing.assert_frame_equal(got,scores.loc[short],check_exact=True)
    save(out/'inference_prefix_verification.json',dict(actual_future_and_truncated_inference_checks=6,model_never_refitted=True,labels_not_in_inference=True))
    os.environ.update(VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    summaries={};receipts=[]
    for policy,f in [('ranker',scores),('masked',baseline.reindex(dates).where(scores.notna()))]:
        summaries[policy]={}
        for split,ds in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            dest=out/'diagnostics'/policy/split;dest.mkdir(parents=True);f.loc[ds].to_csv(dest/'factor.csv');labels.loc[ds].to_csv(dest/'returns.csv')
            r=json.loads(FactorAnalysisTool().execute(factor_csv=str(dest/'factor.csv'),return_csv=str(dest/'returns.csv'),output_dir=str(dest/'analysis'),n_groups=5));receipts.append(r);save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
            summaries[policy][split]=read(dest/'analysis/ic_summary.json')
    corr=scores.corrwith(baseline.reindex(dates),axis=1).dropna();duplicate=bool(corr.abs().mean()>.99)
    save(HERE/'screen_results.json',dict(summaries=summaries,actual_search_fits=50,selected_trial=model.selected_trial,actual_factor_analysis_calls=6,score_duplicate_baseline=duplicate,mean_abs_pearson_baseline=float(corr.abs().mean()),model_input_fields=161,observed_fields=int(sum(np.isfinite(f.to_numpy()).any()for f in features.values())),new_Registry_definitions=0,original_factor_failures_preserved=True,news_not_fabricated=True,account_admission=not duplicate,native_accounts=0))
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    print('PAIRWISE_NATIVE_READY',model.selected_trial,summaries['ranker'],flush=True)

if __name__=='__main__':main()
