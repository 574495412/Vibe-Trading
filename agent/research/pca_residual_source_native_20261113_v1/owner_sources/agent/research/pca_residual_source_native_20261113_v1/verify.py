"""Independent datasets,Gram eigenspaces,source equations,IC and group NAV audit."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.pca_residual_inputs import pca_residual_window
from source_reference import reference


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    out=HERE/'runtime';assert read(out/'completion.json')['status']=='complete'
    frozen=read(HERE/'implementation_freeze.json');protocol=read(HERE/'protocol.json')
    for p,digest in {**frozen['inputs'],**frozen['hashes']}.items():assert sha(p)==digest,p
    price=panel(ROOT/protocol['inputs']['price']);blocked=panel(ROOT/protocol['inputs']['nonordinary'])
    baseline=panel(ROOT/protocol['inputs']['baseline']);raw=panel(out/'raw_pca_residual_reversal.csv')
    nominal=panel(out/'nominal_decision_close.csv');dates,codes=baseline.index,baseline.columns
    original=read(ROOT/protocol['inputs']['prepared'])['markets']['US']
    sources=yaml.safe_load(Path(original['bridge']).read_text())['sources'];nominal_checks=0
    for source in sources:
        if source['symbol'] not in codes:continue
        actual=panel(source['path']).close.reindex(dates)
        pd.testing.assert_series_equal(actual,nominal[source['symbol']],check_names=False,check_exact=True)
        nominal_checks+=len(dates)
    coefficients=prediction_cells=0;max_eigen_z_error=max_source_z_error=max_residual_error=0.
    refits=[]
    for entry in read(out/'model_lineage.json'):
        day=pd.Timestamp(entry['date']);window=price.loc[:day].iloc[-60:]
        good=[symbol for symbol in codes if baseline.at[day,symbol]==baseline.at[day,symbol]
              and np.isfinite(nominal.at[day,symbol]) and nominal.at[day,symbol]>5
              and np.isfinite(window[symbol]).all() and (window[symbol]>0).all()
              and not blocked.loc[window.index,symbol].iloc[1:].any()]
        assert good==entry['symbols']
        a=np.load(entry['model_file']);assert sha(entry['model_file'])==entry['model_sha256']
        np.testing.assert_array_equal(a['prices'],window[good].to_numpy())
        x=np.log(a['prices']);x-=x.mean(axis=0)
        eigenvalues,u=np.linalg.eigh(x@x.T);basis=u[:,-3:]
        # Independent time-space projector,not native PCA().fit or native OLS.
        e=x-basis@(basis.T@x);e-=e.mean(axis=0)
        sd=e.std(axis=0,ddof=1);floor=64*np.finfo(float).eps*np.maximum(1.,np.max(np.abs(x),axis=0))
        z=np.divide(e[-1],sd,out=np.full(len(good),np.nan),where=sd>floor)
        native=a['zscores'];finite=np.isfinite(z)&np.isfinite(native)
        max_eigen_z_error=max(max_eigen_z_error,float(np.max(np.abs(z[finite]-native[finite]))))
        np.testing.assert_allclose(z,native,atol=1e-9,rtol=1e-9,equal_nan=True)
        source_z,source_resid,_=reference(window[good])
        np.testing.assert_allclose(native,source_z,atol=1e-10,rtol=1e-10,equal_nan=True)
        max_source_z_error=max(max_source_z_error,float(np.nanmax(np.abs(native-source_z))))
        max_residual_error=max(max_residual_error,float(np.max(np.abs(a['residuals']-e))))
        design=np.column_stack([np.ones(60),a['factors']])
        coefficient=np.linalg.solve(design.T@design,design.T@x)
        np.testing.assert_allclose(coefficient,a['coefficients'],atol=1e-10,rtol=1e-10)
        coefficients+=a['coefficients'].size
        np.testing.assert_allclose(raw.loc[day,good],-native,atol=1e-12,rtol=1e-12,equal_nan=True)
        assert raw.loc[day,codes.difference(good)].isna().all()
        prediction_cells+=len(good)
        if entry['number'] in [0,20,41]:
            changed=price.copy();changed.loc[changed.index>day]*=17
            selected,original_result=pca_residual_window(price,blocked,baseline.loc[day].notna(),nominal.loc[day],as_of=day)
            _,future=pca_residual_window(changed,blocked,baseline.loc[day].notna(),nominal.loc[day],as_of=day)
            _,truncated=pca_residual_window(price.loc[:day],blocked.loc[:day],baseline.loc[day].notna(),nominal.loc[day],as_of=day)
            pd.testing.assert_series_equal(original_result.zscores,future.zscores,check_exact=True)
            pd.testing.assert_series_equal(original_result.zscores,truncated.zscores,check_exact=True)
            np.testing.assert_allclose(original_result.zscores,native,atol=1e-12,rtol=1e-12,equal_nan=True)
            refits.append(dict(date=str(day.date()),real_model_refit=True,changed_future_and_truncated_exact=True,fit_stocks=len(good)))
    labels=panel(ROOT/protocol['inputs']['labels']).reindex(index=dates,columns=codes)
    for day in dates:
        end=price.index[price.index.to_period('M')==day.to_period('M')+1][-1]
        w=price.loc[day:end]
        valid=np.isfinite(w).all()&w.gt(0).all()&~blocked.loc[day:end].iloc[1:].any()&baseline.loc[day].notna()
        expected=(price.loc[end]/price.loc[day]-1).where(valid)
        np.testing.assert_allclose(labels.loc[day],expected,atol=1e-12,rtol=1e-12,equal_nan=True)
    ic_cells=nav_cells=0;max_ic_error=max_nav_error=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split
        # Use the exact native FA CSV parsing contract,not an alternate parser.
        f=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
        r=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed_ic=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True)
        observed_nav=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True)
        group_values=np.ones(5)
        for day in f.index:
            shared=[s for s in f if np.isfinite(f.at[day,s]) and np.isfinite(r.at[day,s])]
            expected_ic=spearmanr([f.at[day,s] for s in shared],[r.at[day,s] for s in shared]).statistic
            actual=float(observed_ic.loc[day].iloc[0]);error=abs(actual-expected_ic)
            assert error<1e-12;max_ic_error=max(max_ic_error,error);ic_cells+=1
            # Exact rational equal-quantile boundaries,independent of pd.qcut.
            ordered=sorted(shared,key=lambda s:f.at[day,s]);members=[[] for _ in range(5)]
            for rank,symbol in enumerate(ordered,start=1):
                group=min(4,max(0,(5*(rank-1)-1)//(len(shared)-1)))
                members[group].append(symbol)
            step=np.array([sum(float(r.at[day,s]) for s in group)/len(group) for group in members])
            group_values*=1+step
            actual_nav=observed_nav.loc[day].to_numpy();error=float(np.max(np.abs(actual_nav-group_values)))
            assert error<1e-12;max_nav_error=max(max_nav_error,error);nav_cells+=5
    register=read(out/'sdm_registration.json');artifact=register['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    for p,digest in {**frozen['inputs'],**frozen['hashes']}.items():assert sha(p)==digest,p
    save(HERE/'independent_verification.json',dict(models=42,nominal_quote_cells=nominal_checks,
        all_model_datasets_exact=True,independent_OLS_coefficient_cells=coefficients,
        score_cells_verified=prediction_cells,independent_gram_eigen_projection_max_z_error=max_eigen_z_error,
        actual_embedded_source_max_z_error=max_source_z_error,max_projector_residual_error=max_residual_error,
        actual_future_model_refits=refits,monthly_label_cells_checked=int(labels.size),
        native_ic_rows_checked=ic_cells,group_nav_points_checked=nav_cells,
        max_IC_error=max_ic_error,max_group_NAV_error=max_nav_error,
        native_SDM_factor_record_disabled=True,actual_account_benches=0,new_factor_analysis_calls_in_verifier=0,
        independent_account_simulator_used=False,goal_complete=False))
    print('VERIFIED42datasets/models/sourcecalculations;',prediction_cells,'scores;',ic_cells,'ICrows;',nav_cells,'groupNAV;0benches')


if __name__=='__main__':main()
