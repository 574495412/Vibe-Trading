import numpy as np
import pytest

from src.quantlib.source_wide_ridge import SourceWideRidge


def arrays():
    rng = np.random.default_rng(981)
    x = rng.normal(size=(100,4))
    x[:,1] = 2*x[:,0]
    x[::7,2] = np.nan
    x[:,3] = np.nan
    y = x[:,0] - .3*np.nan_to_num(x[:,2])
    return x,y


def test_training_median_mad_clip_and_raw_unknown_preserved():
    x,y = arrays()
    original = x.copy()
    model = SourceWideRidge(x[:70],list("ABCD"))
    mid = np.nanmedian(x[:70,:3],axis=0)
    scale = (np.nanmedian(np.abs(x[:70,:3]-mid),axis=0)+1e-12)*1.4826
    np.testing.assert_array_equal(model.median[:3],mid)
    np.testing.assert_array_equal(model.scale[:3],scale)
    transformed = model.transform(x)
    assert np.max(np.abs(transformed)) <= 3
    assert np.isnan(model.median[-1]) and (transformed[:,-1] == 0).all()
    np.testing.assert_array_equal(x,original)


def test_fit_matches_independent_augmented_least_squares():
    x,y = arrays()
    model = SourceWideRidge(x[:70],list("ABCD"))
    actual = model(x[:70],y[:70],x[70:90],y[70:90],x[90:])
    train = model.transform(x[:70])
    augmented = np.vstack([train,np.sqrt(.05)*np.eye(4)])
    target = np.r_[y[:70],np.zeros(4)]
    coefficients = np.linalg.lstsq(augmented,target,rcond=None)[0]
    np.testing.assert_allclose(model.model.coef_,coefficients,atol=1e-11,rtol=1e-10)
    np.testing.assert_allclose(actual,model.transform(x[90:]) @ coefficients,atol=1e-11,rtol=1e-10)
    assert model.last_record["include_valid"] is False
    assert model.model.coef_[-1] == 0


def test_validation_live_and_future_rows_do_not_fit_preprocessing_or_weights():
    x,y = arrays()
    first = SourceWideRidge(x[:70],list("ABCD"))
    predicted = first(x[:70],y[:70],x[70:90],y[70:90],x[90:])
    altered = x.copy()
    altered[70:,:3] *= -1000
    second = SourceWideRidge(altered[:70],list("ABCD"))
    second(x[:70],y[:70],altered[70:90],-y[70:90]*13,altered[90:])
    np.testing.assert_array_equal(first.median,second.median)
    np.testing.assert_array_equal(first.model.coef_,second.model.coef_)
    np.testing.assert_array_equal(predicted,second.model.predict(second.transform(x[90:])))


def test_normalizer_can_include_training_rows_without_labels():
    x,y = arrays()
    full = np.vstack([x[:70],np.array([[20.,40.,20.,np.nan]])])
    model = SourceWideRidge(full,list("ABCD"))
    model(x[:70],y[:70],x[70:90],y[70:90],x[90:])
    assert model.last_record["normalization_rows"] == 71 and model.last_record["training_rows"] == 70


@pytest.mark.parametrize("case",["infinite","shape","label"])
def test_invalid_data_rejects(case):
    x,y = arrays()
    model = SourceWideRidge(x[:70],list("ABCD"))
    if case == "infinite":
        x[0,0] = np.inf
    elif case == "shape":
        x = x[:,:3]
    else:
        y[0] = np.nan
    with pytest.raises(ValueError):
        model(x[:70],y[:70],x[70:90],y[70:90],x[90:])
