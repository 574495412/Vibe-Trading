"""Native matured weights, supported explicit combination and9actual FA."""
from pathlib import Path
import os,json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE,ROOT,read,save,sha,panel
from src.quantlib.factor_momentum import matured_factor_momentum_weights
from src.quantlib.combination import combine_factors


def main():
    assert not(HERE/'screen_results.json').exists()
    p=read(HERE/'protocol.json');out=HERE/'runtime'
    assert read(HERE/'component_completion.json')['actual_native_factor_analysis_calls']==154
    for path,digest in read(HERE/'model_freeze.json')['files'].items():assert sha(path)==digest,path
    base=panel(p['inputs']['baseline42']['path']);labels=panel(p['inputs']['corrected_labels42']['path'])
    spreads=panel(out/'diagnostic_spreads.csv')
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2026-09-30')
    ends=pd.Series([cal.session_close(pd.Timestamp(r['end']))for r in read(out/'label_windows.json')],index=spreads.index)
    maturity=ends+pd.Timedelta(hours=1)
    decisions=pd.Series([cal.session_close(day)for day in base.index],index=base.index)
    weights,proof=matured_factor_momentum_weights(spreads,ends,maturity,decisions)
    weights.to_csv(out/'weights.csv');save(out/'weight_proofs.json',proof)
    ends.to_csv(out/'economic_endpoints.csv');maturity.to_csv(out/'maturity.csv');decisions.to_csv(out/'decision_clocks.csv')
    fullbase=panel(p['inputs']['baseline68']['path'])
    with np.load(p['inputs']['features']['path'])as archive:
        factors={name:pd.DataFrame(archive[name],index=fullbase.index,columns=fullbase.columns).reindex(base.index)for name in p['features']}
    complete=pd.DataFrame(True,index=base.index,columns=base.columns)
    for values in factors.values():complete &= np.isfinite(values)
    dynamic=combine_factors(factors,method='explicit',weights=weights,standardize=True).composite.where(complete&base.notna())
    static=combine_factors(factors,method='equal',standardize=True).composite.where(complete&base.notna())
    dynamic.to_csv(out/'raw.csv');static.to_csv(out/'static_equal154.csv')
    base.where(dynamic.notna()).to_csv(out/'matched_baseline.csv')
    probes=[]
    for stop in [base.index[6],base.index[20],base.index[34]]:
        clock=decisions.at[stop];later=maturity>clock
        changed=spreads.copy();changed.loc[later]*=-13
        perturbed,_=matured_factor_momentum_weights(changed,ends,maturity,decisions.loc[:stop])
        truncated,_=matured_factor_momentum_weights(spreads[~later],ends[~later],maturity[~later],decisions.loc[:stop])
        pd.testing.assert_frame_equal(weights.loc[:stop],perturbed,check_exact=True)
        pd.testing.assert_frame_equal(perturbed,truncated,check_exact=True)
        changed_features={name:values.copy()for name,values in factors.items()}
        for values in changed_features.values():values.loc[values.index>stop]*=-13
        actual=combine_factors(changed_features,method='explicit',weights=weights,standardize=True).composite.where(complete&base.notna())
        prefix=combine_factors({name:values.loc[:stop]for name,values in factors.items()},method='explicit',weights=weights.loc[:stop],standardize=True).composite.where((complete&base.notna()).loc[:stop])
        pd.testing.assert_frame_equal(dynamic.loc[:stop],actual.loc[:stop],check_exact=True)
        pd.testing.assert_frame_equal(dynamic.loc[:stop],prefix,check_exact=True)
        output_changes=int((actual.loc[actual.index>stop]-dynamic.loc[dynamic.index>stop]).abs().gt(1e-12).sum().sum())
        assert output_changes>0
        probes.append(dict(cutoff=str(stop.date()),future_diagnostic_rows_changed=int(later.sum()),future_composite_values_changed=output_changes,
            past_weight_cells=perturbed.size,past_composite_cells=prefix.size))
    save(out/'causal_probes.json',probes)
    counts=(dynamic.notna()&labels.notna()).sum(axis=1);coverage=bool(counts.ge(50).all())
    save(HERE/'input_verification.json',dict(source_components=154,component_months=68,decisions=42,
        decision_weights_known=int(weights.notna().all(axis=1).sum()),finite_raw_stockmonths=int(dynamic.notna().sum().sum()),
        minimum_raw_stocks=int(dynamic.notna().sum(axis=1).min()),maximum_raw_stocks=int(dynamic.notna().sum(axis=1).max()),
        minimum_joint_stocks=int(counts.min()),maximum_joint_stocks=int(counts.max()),input_coverage_gate=coverage,
        new_Registry_definitions=0,native_weight_calls=7,native_combine_calls=8,goal_complete=False))
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    from src.strategy_store._shared import get_store
    reset_env_config();assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    result=json.loads(SdmRegisterTool().execute(artifact_type='factor',name='Alpha158NativeDiagnosticFactorMomentum_'+HERE.name,
        universe='equity_us',source_url=p['source']['url'],source_paper='EhsaniLinnainmaa2019Jun conference draft framework;local Alpha158diagnosticproxy,notpublishedfactorportfolio',
        formula_latex=r'w_{f,D}=sign(mean(L^{diagnostic}_{f,D-12:D-1}))/sum_f|sign(mean(L_f))|;S=combine_{native}(Z(X),w)',
        theme=['momentum'],columns_required=['native_Registry_Alpha158_154','matured_diagnostic_group_spreads_12m'],
        decay_horizon=21,intended_use='Researchcombination,notacceptedalpha',limitations=';'.join(p['source_differences'])))
    save(out/'sdm_registration.json',result);assert result['status']=='ok',result
    receipts=[];summaries={}
    if coverage:
        for policy,values in [('raw_dynamic',dynamic),('matched_baseline',base.where(dynamic.notna())),('static_equal154',static)]:
            summaries[policy]={}
            for split,dates in [('all',base.index),('first_half',base.index[:21]),('second_half',base.index[21:])]:
                folder=out/'diagnostics'/policy/split;folder.mkdir(parents=True)
                values.loc[dates].to_csv(folder/'factor.csv');labels.loc[dates].to_csv(folder/'returns.csv')
                response=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                receipts.append(dict(policy=policy,split=split,result=response));save(out/'factor_receipts.json',receipts)
                assert response['status']=='ok',response
                summaries[policy][split]=read(folder/'analysis/ic_summary.json')
    predictive=coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if split=='all'else 12)for split,s in summaries.get('raw_dynamic',{}).items())and len(summaries.get('raw_dynamic',{}))==3
    if not predictive:
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=result['artifact']['id'],reason='Frozen native diagnosticfactor-momentum input/predictive gate rejected;no afterresult sign,features,window orweight rescue'))
        assert disabled['status']=='ok';save(out/'sdm_disable.json',disabled)
    save(HERE/'screen_results.json',dict(input_coverage_gate=coverage,predictive_gate=bool(predictive),summaries=summaries,
        actual_component_FA_calls=154,actual_prediction_FA_calls=len(receipts),total_actual_FA_calls=154+len(receipts),
        conditional_account_admission_pending_dedup=bool(predictive),new_accounts=0,new_benches=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('MODEL_PREDICTIVE_SCREEN',summaries.get('raw_dynamic'),predictive,flush=True)


if __name__=='__main__':main()
