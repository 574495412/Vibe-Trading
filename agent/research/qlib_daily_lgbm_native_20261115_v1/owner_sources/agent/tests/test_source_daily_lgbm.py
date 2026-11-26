import numpy as np
import pytest
from src.quantlib.source_daily_lgbm import SourceDailyLGBM

def data():
    rng=np.random.RandomState(71);x=rng.normal(size=(2000,5)).astype('float32');y=2*x[:,0]-x[:,1]+rng.normal(0,.1,2000);x[:,4]=np.nan
    return x,y

def test_source_early_stop_and_saved_model_predictions():
    x,y=data();model=SourceDailyLGBM(list('ABCDE')).fit(x[:1500],y[:1500],x[1500:1800],y[1500:1800]);p=model.predict(x[1800:])
    assert np.corrcoef(p,y[1800:])[0,1]>.85
    assert 0<model.record['best_iteration']<=1000 and model.record['saved_trees']<=1000
    assert len(model.metrics['valid']['l2'])>=model.record['best_iteration']
    from lightgbm import Booster
    restored=Booster(model_str=model.model.model_to_string())
    np.testing.assert_array_equal(p,restored.predict(x[1800:],num_threads=2))
    assert np.isnan(x[:,4]).all()

def test_model_fit_repeats_and_prediction_does_not_mutate_it():
    x,y=data();first=SourceDailyLGBM(list('ABCDE')).fit(x[:1500],y[:1500],x[1500:1800],y[1500:1800]);before=first.model.model_to_string()
    changed=x[1800:].copy();changed[-1,:2]*=9;p=first.predict(changed)
    assert first.model.model_to_string()==before
    second=SourceDailyLGBM(list('ABCDE')).fit(x[:1500],y[:1500],x[1500:1800],y[1500:1800])
    np.testing.assert_array_equal(first.predict(x[1800:]),second.predict(x[1800:]))

def test_unfitted_and_unknown_targets_reject():
    x,y=data();m=SourceDailyLGBM(list('ABCDE'))
    with pytest.raises(ValueError,match='fitted'):m.predict(x[:2])
    y[0]=np.nan
    with pytest.raises(ValueError,match='finite targets'):m.fit(x[:1500],y[:1500],x[1500:],y[1500:])
