"""Native source-input/Registry/factor_analysis chain; no account simulation."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,math,os,sqlite3
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from backtest.loaders.corwin_schultz_spread import monthly_corwin_schultz
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def scalar_pair(h,l,c,v,i,j):
    if i==0:return None
    for k in [i-1,i]:
        high,low,close,volume=h[k,j],l[k,j],c[k,j],v[k,j]
        if not all(math.isfinite(x)for x in [high,low,close,volume]):return None
        if not(low>0 and close>0 and volume>0 and high>low and high/low<=8):return None
        if close>high+high*1e-10 or close<low-high*1e-10:return None
    high,low=h[i,j],l[i,j];prior=c[i-1,j]
    if prior<low:high,low=high-low+prior,prior
    elif prior>high:high,low=prior,low+prior-high
    beta=math.log(high/low)**2+math.log(h[i-1,j]/l[i-1,j])**2
    gamma=math.log(max(high,h[i-1,j])/min(low,l[i-1,j]))**2
    constant=3-2*math.sqrt(2);alpha=(math.sqrt(2*beta)-math.sqrt(beta))/constant-math.sqrt(gamma/constant)
    return 2*math.tanh(alpha/2)

def main():
    assert not(HERE/'screen_results.json').exists()
    assert '26 passed'in(HERE/'tests_final.log').read_text()
    p=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    for k,path in paths.items():assert sha(path)==p['inputs'][k]['sha256'],str(path)
    catalog=read(paths['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=[n for n in names if n not in virtual and Path(n).is_file()]
    additional=['dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv','us_edge_liquidity_native_20261112_v1/runtime/inputs_recent/core_equity_neg_edge_spread_21.csv','us_edge_liquidity_native_20261112_v1/runtime/inputs_recent/core_equity_neg_edge_spread_63.csv','operating_indicators_source_native_20261114_v1/runtime/analysis/raw.csv','market_leverage_source_native_20261114_v1/runtime/analysis/raw.csv']
    real=sorted(set(real+[str(HERE.parent/name)for name in additional if(HERE.parent/name).is_file()]))
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=bundle.parent/'baseline.csv'
    owners=[ROOT/name for name in ['agent/backtest/loaders/corwin_schultz_spread.py','agent/src/factors/zoo/core/cs_highlow_spread_month.py','agent/tests/test_corwin_schultz_spread.py','agent/tests/factors/test_core_registry.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += [HERE/'prepare.py',HERE/'tests_final.log',HERE/'protocol.json',HERE/'source_receipts.json']
    frozen={str(x):sha(x)for x in owners+[Path(n)for n in real]+[bundle,axes]}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_real_features=True,owner_and_peer_hashes=frozen,inputs=p['inputs']))
    out=HERE/'runtime';out.mkdir(exist_ok=False)
    baseline=panel(paths['baseline']);labels=panel(paths['labels']);dates=baseline.index;codes=baseline.columns
    assert len(dates)==42 and len(codes)==495 and labels.index.equals(dates)and labels.columns.equals(codes)
    volume=panel(paths['volume']).reindex(columns=codes)
    cols=['historical_symbol','date']+['nominal_candidate_'+name for name in ['high','low','close']]
    table=ds.dataset(paths['nominal']).to_table(columns=cols,filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas();table['date']=pd.to_datetime(table['date'])
    ohlc={name:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+name).rename(columns=lambda s:s+'.US').reindex(index=volume.index,columns=codes).rename_axis(columns=None).astype(float)for name in ['high','low','close']}
    mask=pd.DataFrame(False,index=volume.index,columns=codes)
    for event in read(paths['base_config'])['us_corporate_actions']:
        if event['kind']in {'dividend','cash_dividend'}or event['symbol']not in codes:continue
        day=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
        if volume.index[0]<=day<=volume.index[-1]:mask.at[volume.index[volume.index.searchsorted(day)],event['symbol']]=True
    prepared=monthly_corwin_schultz(ohlc,volume,dates,event_mask=mask);estimates=prepared['spread']
    # Independently scalar-evaluate every actual source pair used by the42
    # decisions. This is input reconciliation, not an independent account.
    high,low,close=[ohlc[k].to_numpy(dtype=float)for k in ['high','low','close']];v=volume.to_numpy(dtype=float)
    checked_pairs=unknown_pairs=checked_months=unknown_months=0;max_error=0.
    for day in dates:
        idx=np.flatnonzero(volume.index.to_period('M')==day.to_period('M'))
        for j,symbol in enumerate(codes):
            values=[]
            for i in idx:
                expected=scalar_pair(high,low,close,v,i,j);observed=prepared['daily_spread'].iloc[i,j]
                if expected is None:assert pd.isna(observed);unknown_pairs+=1;continue
                error=abs(expected-observed);assert error<2e-13,(day,symbol,error);max_error=max(max_error,error);checked_pairs+=1;values.append(max(expected,0))
            crosses=mask.iloc[max(0,idx[0]-1):idx[-1]+1,j].any();actual=estimates.at[day,symbol]
            if len(values)<12 or crosses:assert pd.isna(actual);unknown_months+=1
            else:
                expected=math.fsum(values)/len(values);assert abs(expected-actual)<2e-13;(checked_months:=checked_months+1)
    pivot=pd.Timestamp('2024-12-31');changed={k:f.copy()for k,f in ohlc.items()};v2=volume.copy()
    for f in changed.values():f.loc[f.index>pivot]*=11
    v2.loc[v2.index>pivot]*=13
    perturbed=monthly_corwin_schultz(changed,v2,dates[dates<=pivot],event_mask=mask)['spread']
    prefix=monthly_corwin_schultz({k:f.loc[:pivot]for k,f in ohlc.items()},volume.loc[:pivot],dates[dates<=pivot],event_mask=mask.loc[:pivot])['spread']
    pd.testing.assert_frame_equal(estimates.loc[:pivot],perturbed,check_exact=True);pd.testing.assert_frame_equal(estimates.loc[:pivot],prefix,check_exact=True)
    registry=Registry();meta=registry.get(p['factor_id']).meta;save(out/'metadata.json',meta)
    raw=registry.compute(p['factor_id'],dict(close=ohlc['close'].reindex(dates),cs_highlow_spread_month=estimates)).where(baseline.notna())
    estimates.to_csv(out/'estimated_spread.csv');raw.to_csv(out/'raw.csv')
    save(out/'input_verification.json',dict(coverage=prepared['coverage'],scalar_valid_pairs=checked_pairs,unknown_pairs=unknown_pairs,scalar_valid_months=checked_months,unknown_months=unknown_months,maximum_pair_abs_error=max_error,real_future_perturbation_exact=True,actual_prefix_exact=True,known_action_mask_cells=int(mask.sum().sum()),zero_feature_cells=int(raw.eq(0).sum().sum()),new_market_or_financial_requests=0))
    compared=[];skipped=[]
    def peers():
        for n in real:yield n,panel(n)
        axis=panel(axes)
        with np.load(bundle)as archive:
            for n in virtual:yield n,pd.DataFrame(archive[n.split(':',1)[1]],index=axis.index,columns=axis.columns)
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce');common=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer than20dates with30stocks'));continue
        compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(x['mean_abs_pearson']>.99 for x in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Available scoped cached peers including oldEDGE21/63 and lag2DollarVolume,not allRegistry'))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source_url'],source_paper='PinnedOpenSourceAPBidAskSpread/CorwinSchultz estimator;full original papers unread',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=meta['decay_horizon'],intended_use='Frozen positive estimated-spread characteristic',limitations=';'.join(p['source_differences'])))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'and registration['artifact']['decay_horizon']==21
    coverage=bool((raw.notna()&labels.notna()).sum(axis=1).ge(50).all());summaries={};receipts=[]
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
            summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
    if not(gate and not duplicate):
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='Frozen source-positiveCSspread fails predictive/coverage/dedupgate;no sign/window/threshold rescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
    for name,h in frozen.items():assert sha(name)==h,name
    save(HERE/'screen_results.json',dict(status='native_source_spread_screen_complete',summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),minimum_stocks_per_date=int((raw.notna()&labels.notna()).sum(axis=1).min()),new_accounts=0,new_benches=0,goal_complete=False,independent_OOS=False))
    print('NATIVE_CS_SPREAD_SCREEN',summaries,'duplicate',duplicate,flush=True)
if __name__=='__main__':main()
