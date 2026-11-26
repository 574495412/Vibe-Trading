"""Independent OLS/calendars/cause tests for the monthly FF3 source contract."""
import io
import zipfile
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
import exchange_calendars as xcals
from src.factors.registry import Registry,RegistryError
from src.factors.zoo.core.ff3_residual_momentum_36_11 import compute,endpoint_residuals
from backtest.loaders.monthly_ff3_inputs import prepare_monthly_ff3_inputs,read_french_monthly

ID='core_ff3_residual_momentum_36_11'

def monthly_panel():
    rng=np.random.default_rng(931);index=pd.date_range('2017-01-31',periods=96,freq='ME');columns=['A.US','B.US']
    x=rng.normal(0,.04,(96,3));y=.003+x@np.array([.8,-.3,.6])+rng.normal(.001,.015,96)
    def frame(values):return pd.DataFrame(np.column_stack([values,values*1.2]),index=index,columns=columns)
    return {'close':frame(np.full(96,100.)), 'prior_month_excess_return':frame(y),**{name:frame(x[:,n]) for n,name in enumerate(['prior_month_mktrf','prior_month_smb','prior_month_hml'])}}

def test_registry_matches_independent_statsmodels_endpoint_sequence():
    panel=monthly_panel();result=Registry().compute(ID,panel);residual=[]
    for end in range(35,len(result)):
        x=np.column_stack([panel[n].iloc[end-35:end+1,0] for n in ['prior_month_mktrf','prior_month_smb','prior_month_hml']]);y=panel['prior_month_excess_return'].iloc[end-35:end+1,0]
        residual.append(sm.OLS(y.to_numpy(),sm.add_constant(x)).fit().resid[-1])
    expected=pd.Series([np.nan]*35+residual,index=result.index).rolling(11,min_periods=11).mean()/pd.Series([np.nan]*35+residual,index=result.index).rolling(11,min_periods=11).std(ddof=1)
    np.testing.assert_allclose(result.iloc[:,0],expected,rtol=1e-11,atol=1e-12,equal_nan=True)
    assert result.iloc[:45].isna().all().all() and result.iloc[45].notna().all()
    # Endpoint errors from different regressions differ from taking an entire
    # eleven-error vector under the final beta; prevent estimator substitution.
    x=np.column_stack([panel[n].iloc[-36:,0] for n in ['prior_month_mktrf','prior_month_smb','prior_month_hml']]);r=sm.OLS(panel['prior_month_excess_return'].iloc[-36:,0].to_numpy(),sm.add_constant(x)).fit().resid[-11:]
    assert abs(result.iloc[-1,0]-r.mean()/r.std(ddof=1))>1e-3

def test_future_mutation_does_not_change_earlier_endpoint_scores():
    panel=monthly_panel();before=compute(panel);changed={k:v.copy() for k,v in panel.items()}
    for key in changed:changed[key].iloc[65:]*=3
    pd.testing.assert_frame_equal(before.iloc[:65],compute(changed).iloc[:65])

def test_missing_observation_invalidates_dependent_windows_without_compression():
    panel=monthly_panel();panel['prior_month_excess_return'].iloc[48,0]=np.nan;result=compute(panel)
    assert result.iloc[48:94,0].isna().all() and pd.notna(result.iloc[94,0])
    for key in panel:panel[key]=panel[key].drop(panel[key].index[20])
    with pytest.raises(ValueError,match='consecutive calendar months'):compute(panel)

def test_singular_design_and_exact_factor_fit_remain_unknown():
    panel=monthly_panel();panel['prior_month_hml']=panel['prior_month_smb'].copy();assert compute(panel).isna().all().all()
    panel=monthly_panel();panel['prior_month_excess_return']=.03+panel['prior_month_mktrf']*.8-panel['prior_month_smb']*.4+panel['prior_month_hml']*.6;assert compute(panel).isna().all().all()

def test_registry_requires_aligned_monthly_inputs():
    panel=monthly_panel();panel['prior_month_smb']=panel['prior_month_smb'].iloc[:,::-1]
    with pytest.raises(RegistryError,match='identical index and columns'):Registry().compute(ID,panel)

def daily_inputs():
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2025-01-10');index=cal.sessions_in_range('2020-01-01','2024-12-31');close=pd.DataFrame({'A.US':100*np.exp(np.arange(len(index))*.0004)},index=index);months=pd.period_range('2020-01','2024-12',freq='M');rng=np.random.default_rng(840);ff=pd.DataFrame(rng.normal(.002,.02,(len(months),4)),index=months,columns=['Mkt-RF','SMB','HML','RF']);return close,ff

def test_native_monthly_adapter_lags_both_stock_and_factor_inputs():
    close,ff=daily_inputs();panel,returns,receipt=prepare_monthly_ff3_inputs(close,ff);assert returns.iloc[0].isna().all();month=pd.Period('2023-06');row=pd.Timestamp('2023-06-30');prev=pd.Timestamp('2023-05-31');assert panel['prior_month_excess_return'].loc[row,'A.US']==pytest.approx(returns.loc[prev,'A.US']-ff.loc[month-1,'RF']);assert panel['prior_month_smb'].loc[row,'A.US']==ff.loc[month-1,'SMB']
    changed=close.copy();changed.loc['2023-06-01':]*=5;other,_,_=prepare_monthly_ff3_inputs(changed,ff);pd.testing.assert_frame_equal(panel['prior_month_excess_return'].loc[:row],other['prior_month_excess_return'].loc[:row]);assert receipt['one_month_lag']

def test_adapter_rejects_missing_session_and_partial_terminal_month():
    close,ff=daily_inputs()
    for changed in [close.drop(close.index[12]),close.iloc[:-1]]:
        with pytest.raises(ValueError,match='complete first-to-last'):prepare_monthly_ff3_inputs(changed,ff)

def test_nonordinary_action_masks_only_asset_month_before_lagging():
    close,ff=daily_inputs();panel,returns,_=prepare_monthly_ff3_inputs(close,ff,nonordinary_actions=[dict(symbol='A.US',date='2023-05-16',kind='split')]);assert pd.isna(returns.loc['2023-05-31','A.US']);assert pd.isna(panel['prior_month_excess_return'].loc['2023-06-30','A.US']);assert pd.notna(panel['prior_month_excess_return'].loc['2023-07-31','A.US'])

def test_monthly_french_percent_units_annual_exclusion_and_vintage(tmp_path):
    p=tmp_path/'ff.zip'
    with zipfile.ZipFile(p,'w') as z:z.writestr('F-F_Research_Data_Factors.csv','This file was created using the 202609 CRSP database.\n,Mkt-RF,SMB,HML,RF\n202001,1,2,3,0.1\n202002,-99.99,2,3,0.2\n Annual Factors\n2020,11,22,33,0.4\n')
    result=read_french_monthly(p);assert len(result)==2 and result.loc['2020-01','Mkt-RF']==.01 and pd.isna(result.loc['2020-02','Mkt-RF'])
    with pytest.raises(ValueError,match='vintage mismatch'):read_french_monthly(p,expected_vintage='202608')
