from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.quantlib.neutralization import price_pca_residuals
from backtest.loaders.pca_residual_inputs import pca_residual_window
from src.factors.registry import Registry


def prices():
    rng=np.random.default_rng(1451)
    dates=xcals.get_calendar('XNYS',start='2022-01-01',end='2023-01-01').sessions[:100]
    common=rng.normal(0,.01,(len(dates),3))@rng.normal(0,1,(3,12))
    values=100*np.exp(np.cumsum(common+rng.normal(0,.01,common.shape),axis=0))
    return pd.DataFrame(values,index=dates,columns=[f'S{i}' for i in range(12)])


def reference(frame):
    path=Path(__file__).resolve().parents[1]/'research/pca_residual_source_native_20261113_v1/source_reference.py'
    spec=importlib.util.spec_from_file_location('pca_source_reference',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.reference(frame)


def test_native_pca_ols_and_sample_sd_match_actual_embedded_source():
    p=prices().iloc[:60];actual=price_pca_residuals(p);z,residuals,factors=reference(p)
    np.testing.assert_allclose(actual.zscores,z,rtol=1e-11,atol=1e-11)
    np.testing.assert_allclose(actual.residuals,residuals,rtol=1e-11,atol=1e-12)
    np.testing.assert_allclose(actual.factors,factors[:,1:],rtol=1e-11,atol=1e-12)
    assert actual.coefficients.shape==(4,12)


def test_price_unit_and_column_permutation_invariance():
    p=prices().iloc[:60];first=price_pca_residuals(p)
    scale=pd.Series(np.geomspace(.01,100,len(p.columns)),index=p.columns)
    second=price_pca_residuals((p*scale)[list(reversed(p.columns))])
    np.testing.assert_allclose(first.zscores,second.zscores.reindex(p.columns),atol=1e-10)


def test_exact_three_factor_price_residual_has_no_fabricated_signal():
    p=prices().iloc[:60];p[:]=np.exp(np.arange(60)[:,None]*np.linspace(.001,.01,12)[None,:])
    assert price_pca_residuals(p).zscores.isna().all()


@pytest.mark.parametrize('kind',['nan','zero','few'])
def test_missing_nonpositive_and_undersized_windows_rejected(kind):
    p=prices().iloc[:60].copy()
    if kind=='nan':p.iloc[0,0]=np.nan
    elif kind=='zero':p.iloc[0,0]=0
    else:p=p.iloc[:3]
    with pytest.raises(ValueError):price_pca_residuals(p)


def test_native_input_clock_gap_boundary_nominal_price_and_eligibility():
    p=prices();b=pd.DataFrame(False,index=p.index,columns=p.columns)
    eligible=pd.Series(True,index=p.columns);nominal=p.iloc[59].copy()
    b.iloc[30,0]=True;p.iloc[20,1]=np.nan;eligible.iloc[2]=False;nominal.iloc[3]=5.
    selected,result=pca_residual_window(p,b,eligible,nominal,as_of=p.index[59])
    assert list(selected)==list(p.columns[4:]) and len(selected)==60
    future=p.copy();future.iloc[60:]*=100
    other,r=pca_residual_window(future,b,eligible,nominal,as_of=p.index[59])
    truncated,t=pca_residual_window(p.iloc[:60],b.iloc[:60],eligible,nominal,as_of=p.index[59])
    pd.testing.assert_frame_equal(selected,other,check_exact=True)
    pd.testing.assert_series_equal(result.zscores,r.zscores,check_exact=True)
    pd.testing.assert_series_equal(result.zscores,t.zscores,check_exact=True)


def test_registry_score_is_negative_source_z_without_zero_filling():
    index=pd.date_range('2023-01-01',periods=3);z=pd.DataFrame([[1.,-1.,np.nan],[2.,3.,4.],[1.,2.,3.]],index=index)
    result=Registry().compute('core_pca_price_residual_reversal',dict(close=z*0+100,pca_price_residual_zscore=z))
    pd.testing.assert_frame_equal(result,-z)


def test_native_quantlib_tool_exposes_complete_window_price_pca():
    import json
    from src.tools.quantlib_tool import QuantlibCallTool
    p=prices().iloc[:12,:6]
    envelope={'__dataframe__':dict(data=p.to_numpy().tolist(),columns=list(p),index=list(map(str,p.index)))}
    response=json.loads(QuantlibCallTool().execute(action='call',module='neutralization',
        function='price_pca_residuals',kwargs={'prices':envelope,'n_components':3}))
    assert response['ok'] and '__dataframe__' in response['result']['residuals']
    assert len(response['result']['zscores']['__series__']['values'])==6
