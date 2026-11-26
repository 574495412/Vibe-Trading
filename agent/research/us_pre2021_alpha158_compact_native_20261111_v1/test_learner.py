"""Adversarial information-clock tests; no hypothetical account simulation."""
import numpy as np
import pandas as pd
import pytest
from learner import forecast, ALPHA158


def sample():
    dates=pd.date_range('2018-01-31',periods=30,freq='ME');cols=list('ABCDEFGH')
    rng=np.random.default_rng(41)
    raw={n:pd.DataFrame(rng.normal(size=(30,8)),index=dates,columns=cols) for n in ['momentum','acceleration','filing']}
    for name in ALPHA158:
        raw[name]=pd.DataFrame(rng.normal(size=(30,8)),index=dates,columns=cols)
        raw[name].iloc[::4,::3]=np.nan
    raw['filing'].iloc[::2,::3]=np.nan
    baseline=raw['momentum'].rank(axis=1,pct=True)
    labels=pd.DataFrame(rng.normal(size=(30,8)),index=dates,columns=cols)
    ends=pd.Series(dates+pd.offsets.MonthEnd(2),index=dates)
    return raw,baseline,labels,ends


def test_current_unfinished_labels_cannot_change_past_weights():
    raw,base,y,ends=sample();pivot=base.index[20]
    before=forecast(raw,base,y,ends,window=12,min_months=6)
    y.loc[ends>pivot]*=-11
    after=forecast(raw,base,y,ends,window=12,min_months=6)
    pd.testing.assert_frame_equal(before['weights'].loc[:pivot],after['weights'].loc[:pivot],check_exact=True)
    pd.testing.assert_frame_equal(before['scores'].loc[:pivot],after['scores'].loc[:pivot],check_exact=True)
    row=before['records'][20]
    assert row['last_training_decision']==str(base.index[18].date())


def test_warmup_preserves_original_unknown_filing_and_scores():
    raw,base,y,ends=sample();missing=raw['filing'].isna().copy()
    r=forecast(raw,base,y,ends,window=24,min_months=12)
    assert r['fitted'].iloc[:13].eq(False).all() and r['fitted'].iloc[13]
    pd.testing.assert_frame_equal(r['scores'].iloc[:13],base.iloc[:13],check_exact=True)
    pd.testing.assert_frame_equal(raw['filing'].isna(),missing)
    pd.testing.assert_frame_equal(r['scores'].notna(),base.notna())


def test_label_end_at_or_before_feature_time_rejects():
    raw,base,y,ends=sample();ends.iloc[7]=base.index[7]
    with pytest.raises(ValueError,match='strictly after'):forecast(raw,base,y,ends)


def test_future_feature_permutation_cannot_change_previous_predictions():
    raw,base,y,ends=sample();pivot=base.index[20]
    before=forecast(raw,base,y,ends,window=12,min_months=6)
    for f in raw.values():f.loc[f.index>pivot]=f.loc[f.index>pivot].iloc[:,::-1].to_numpy()
    after=forecast(raw,base,y,ends,window=12,min_months=6)
    pd.testing.assert_frame_equal(before['scores'].loc[:pivot],after['scores'].loc[:pivot],check_exact=True)


def test_auxiliary_features_keep_raw_missingness_and_eligibility():
    raw,base,y,ends=sample();missing=raw[ALPHA158[0]].isna().copy()
    result=forecast(raw,base,y,ends,window=12,min_months=6)
    pd.testing.assert_frame_equal(result['scores'].notna(),base.notna())
    pd.testing.assert_frame_equal(raw[ALPHA158[0]].isna(),missing)
    pd.testing.assert_frame_equal(result['features'][ALPHA158[0]+'_missing'],missing.astype(float))
    assert result['features'][ALPHA158[0]].where(missing).stack().eq(0).all()
