"""Adversarial tests of mature labels and whole-month validation boundaries."""
import pandas as pd
import pytest
import numpy as np
from src.quantlib.factor_learning import matured_monthly_split,monthly_model_scores


def sample():
    dates=pd.date_range('2020-01-31',periods=45,freq='ME')
    ends=pd.Series(dates+pd.offsets.MonthEnd(1),index=dates)
    return dates,ends


def test_known_endpoint_equality_and_whole_month_partitions():
    dates,ends=sample();asof=dates[30];split=matured_monthly_split(dates,ends,asof)
    assert len(split.train)==18 and len(split.valid)==6 and not len(split.purged)
    assert ends.at[split.valid[-1]]==asof
    assert ends.loc[split.train].max()<=split.valid[0]
    assert set(split.train).isdisjoint(split.valid) and split.valid[-1]<asof


def test_unfinished_old_labels_are_excluded_and_validation_overlap_is_purged():
    dates,ends=sample();asof=dates[30]
    ends.iloc[18]=asof+pd.Timedelta(days=1)
    ends.iloc[21]=dates[26] # trained observation crossing the validation boundary
    split=matured_monthly_split(dates,ends,asof)
    assert dates[18] not in split.train and dates[18] not in split.valid
    assert split.train[0]>=dates[6] # immature labels cannot extend the calendar window
    assert dates[21] in split.purged and dates[21] not in split.train
    assert ends.loc[split.train].max()<=split.valid[0]


def test_future_endpoints_and_truncated_future_do_not_change_past_split():
    dates,ends=sample();asof=dates[30];before=matured_monthly_split(dates,ends,asof)
    changed=ends.copy();changed.loc[dates>asof]+=pd.Timedelta(days=777)
    after=matured_monthly_split(dates,changed,asof)
    prefix=matured_monthly_split(dates[:31],ends.iloc[:31],asof)
    for field in ('train','valid','purged'):
        pd.testing.assert_index_equal(getattr(before,field),getattr(after,field))
        pd.testing.assert_index_equal(getattr(before,field),getattr(prefix,field))


def test_warmup_and_calendar_gaps_are_not_filled():
    dates,ends=sample();assert matured_monthly_split(dates,ends,dates[17]) is None
    keep=dates.delete(8);split=matured_monthly_split(keep,ends.reindex(keep),dates[25])
    assert dates[8] not in split.train and dates[8] not in split.valid


@pytest.mark.parametrize('change',['unordered','same_month','bad_endpoint','timezone','bad_window','unknown_asof'])
def test_invalid_contracts_reject(change):
    dates,ends=sample();args={};asof=dates[30]
    if change=='unordered':dates=dates[::-1];ends=ends.reindex(dates)
    if change=='same_month':dates=dates.insert(1,dates[0]-pd.Timedelta(days=1));ends=ends.reindex(dates)
    if change=='bad_endpoint':ends.iloc[1]=dates[1]
    if change=='timezone':ends=ends.dt.tz_localize('UTC')
    if change=='bad_window':args['window']=10
    if change=='unknown_asof':asof=pd.Timestamp('2026-01-01')
    with pytest.raises(ValueError):matured_monthly_split(dates,ends,asof,**args)


def model_data():
    dates,ends=sample();rng=np.random.default_rng(513);cols=list('ABCDEFGHIJKL')
    baseline=pd.DataFrame(rng.normal(size=(len(dates),len(cols))),index=dates,columns=cols)
    features={'trend':baseline.copy(),'event':baseline*.6+pd.DataFrame(rng.normal(size=baseline.shape),index=dates,columns=cols)}
    features['event'].iloc[:10,:]=np.nan
    labels=baseline*.3+features['event'].fillna(0)*.2
    return features,baseline,labels,ends


def clock_test_callback(x,y,v,z,live):
    """Test-only deterministic learner; never used to claim model accuracy/ROI."""
    weights=np.nansum(x*y[:,None],axis=0)+.1*np.nansum(v*z[:,None],axis=0)
    return np.nan_to_num(live)@weights


def test_monthly_forecast_keeps_unmatured_labels_out_and_never_filters_live_by_label():
    raw,base,y,ends=model_data();dates=base.index[20:]
    before=monthly_model_scores(raw,base,y,ends,clock_test_callback,evaluation_dates=dates,minimum_rows=10)
    unknown=y.copy();unknown.iloc[-1]=np.nan
    after=monthly_model_scores(raw,base,unknown,ends,clock_test_callback,evaluation_dates=dates,minimum_rows=10)
    pd.testing.assert_frame_equal(before['scores'],after['scores'],check_exact=True)
    assert after['scores'].iloc[-1].notna().all()
    assert all(r['latest_validation_label_end']<=r['decision'] for r in after['records'])


def test_future_features_labels_and_history_truncation_do_not_revise_predictions():
    raw,base,y,ends=model_data();pivot=base.index[30];dates=base.index[20:]
    before=monthly_model_scores(raw,base,y,ends,clock_test_callback,evaluation_dates=dates,minimum_rows=10)
    changed_y=y.copy();changed_y.loc[ends>pivot]*=-999
    changed_x={k:v.copy() for k,v in raw.items()}
    for frame in changed_x.values():frame.loc[frame.index>pivot]*=-777
    after=monthly_model_scores(changed_x,base,changed_y,ends,clock_test_callback,evaluation_dates=dates,minimum_rows=10)
    prefix=monthly_model_scores({k:v.loc[:pivot] for k,v in raw.items()},base.loc[:pivot],y.loc[:pivot],ends.loc[:pivot],clock_test_callback,evaluation_dates=dates[dates<=pivot],minimum_rows=10)
    pd.testing.assert_frame_equal(before['scores'].loc[:pivot],after['scores'].loc[:pivot],check_exact=True)
    pd.testing.assert_frame_equal(before['scores'].loc[:pivot],prefix['scores'],check_exact=True)


def test_warmup_is_explicit_and_native_missing_features_survive_to_callback():
    raw,base,y,ends=model_data();seen=[]
    def model(x,a,v,b,live):
        seen.append(np.isnan(x).any());return clock_test_callback(x,a,v,b,live)
    out=monthly_model_scores(raw,base,y,ends,model,evaluation_dates=base.index[15:21],minimum_rows=10)
    pd.testing.assert_frame_equal(out['scores'].iloc[:3],base.iloc[15:18],check_exact=True)
    assert all(r['mode']=='warmup_baseline' for r in out['records'][:3]) and any(seen)


@pytest.mark.parametrize('bad',['constant','nonfinite','wrongshape'])
def test_invalid_model_predictions_reject_before_funded_account(bad):
    raw,base,y,ends=model_data()
    def model(x,a,v,b,live):
        if bad=='constant':return np.zeros(len(live))
        if bad=='nonfinite':return np.full(len(live),np.nan)
        return np.ones((len(live),1))
    with pytest.raises(ValueError):monthly_model_scores(raw,base,y,ends,model,evaluation_dates=base.index[20:21],minimum_rows=10)


def test_explicit_macro_levels_and_raw_return_labels_keep_their_units():
    raw,base,y,ends=model_data();seen=[]
    raw['macro']=pd.DataFrame(np.repeat(np.arange(len(base))[:,None]/100,base.shape[1],axis=1),index=base.index,columns=base.columns)
    def fit(x,a,v,b,live):
        seen.append((x.copy(),a.copy(),live.copy()))
        return clock_test_callback(x,a,v,b,live)
    day=base.index[30]
    monthly_model_scores(raw,base,y,ends,fit,evaluation_dates=base.index[30:31],minimum_rows=10,unranked_features=('macro',),rank_labels=False)
    x,a,live=seen[0]
    assert np.array_equal(live[:,-1],np.repeat(.3,len(live)))
    split=matured_monthly_split(base.index,ends,day)
    assert np.array_equal(a,y.reindex(split.train).to_numpy().ravel())
    assert np.unique(x[:,-1]).size==len(split.train)


@pytest.mark.parametrize('kwargs',[{'unranked_features':['unknown']},{'unranked_features':['trend','trend']},{'rank_labels':None}])
def test_implicit_mixed_transforms_reject(kwargs):
    raw,base,y,ends=model_data()
    with pytest.raises(ValueError,match='transform'):
        monthly_model_scores(raw,base,y,ends,clock_test_callback,evaluation_dates=base.index[20:21],minimum_rows=10,**kwargs)
