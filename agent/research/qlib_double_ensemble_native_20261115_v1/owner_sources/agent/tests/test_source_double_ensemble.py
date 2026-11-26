import numpy as np
import pandas as pd
import pytest
from src.quantlib.source_double_ensemble import SourceDoubleEnsemble

def arrays():
    rng=np.random.RandomState(8);x=rng.normal(size=(1500,8));y=2*x[:,0]-x[:,1]+rng.normal(0,.1,1500)
    x[:,7]=np.nan
    return x[:1100],y[:1100],x[1100:1400],y[1100:1400],x[1400:]

def test_real_ensemble_roundtrip_reweight_selection_and_repeatability():
    a=arrays();names=[f'F{i}'for i in range(8)];model=SourceDoubleEnsemble(names);p=model(*a)
    assert np.ptp(p)>0 and len(model.model.ensemble)==3
    assert len(model.last_record['submodels'][0]['features'])==8
    assert len(model.last_record['submodels'][1]['features'])<8
    assert model.last_record['submodels'][1]['weights_min']!=model.last_record['submodels'][1]['weights_max']
    assert np.corrcoef(p,2*a[-1][:,0]-a[-1][:,1])[0,1]>.8
    live=pd.DataFrame(a[-1],columns=names);parts=[]
    for sub,features in zip(model.model.ensemble,model.model.sub_features):
        reloaded=__import__('lightgbm').Booster(model_str=sub.model_to_string())
        parts.append(reloaded.predict(live.loc[:,features].to_numpy(),num_threads=2))
    np.testing.assert_allclose(p,np.mean(parts,axis=0),rtol=1e-14,atol=1e-14)
    repeat=SourceDoubleEnsemble(names);np.testing.assert_array_equal(p,repeat(*a))

def test_validation_and_future_live_values_do_not_fit_source_model():
    a=list(arrays());names=[f'F{i}'for i in range(8)];first=SourceDoubleEnsemble(names);p=first(*a)
    a[3]=a[3]*-19;a[4]=a[4].copy();a[4][-1,:3]*=7
    second=SourceDoubleEnsemble(names);q=second(*a)
    assert [m.model_to_string()for m in first.model.ensemble]==[m.model_to_string()for m in second.model.ensemble]
    np.testing.assert_array_equal(p[:-1],q[:-1])

def test_unknown_field_stays_unknown_and_invalid_target_rejected():
    a=list(arrays());before=a[0].copy();m=SourceDoubleEnsemble([f'F{i}'for i in range(8)]);m(*a)
    np.testing.assert_array_equal(a[0],before);assert np.isnan(a[0][:,7]).all()
    a[1]=a[1].copy();a[1][0]=np.nan
    with pytest.raises(ValueError,match='finite-target'):m(*a)

@pytest.mark.parametrize('names',[[],['A','A']])
def test_feature_names_must_be_explicit_and_unique(names):
    with pytest.raises(ValueError,match='unique'):SourceDoubleEnsemble(names)
