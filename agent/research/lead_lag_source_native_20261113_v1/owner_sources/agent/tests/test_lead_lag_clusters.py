import numpy as np
import pandas as pd
import pytest

from src.quantlib.lead_lag_clusters import distance_lead_lag_matrix, rw_projection, LeadLagClusterModel
from src.factors.registry import Registry


def scalar_dcor(x,y):
    a=np.array([[abs(i-j) for j in x] for i in x])
    b=np.array([[abs(i-j) for j in y] for i in y])
    a=a-a.mean(0)[None,:]-a.mean(1)[:,None]+a.mean()
    b=b-b.mean(0)[None,:]-b.mean(1)[:,None]+b.mean()
    return np.sqrt(max(0.,np.sum(a*b))/np.sqrt(np.sum(a*a)*np.sum(b*b)))


def test_distance_auc_orientation_and_all_pair_scalar_agreement():
    rng=np.random.default_rng(11);x=rng.normal(size=(45,4))
    actual=distance_lead_lag_matrix(x,5)
    for i in range(4):
        for j in range(i+1,4):
            a=sum(scalar_dcor(x[:-lag,i],x[lag:,j]) for lag in range(1,6))
            b=sum(scalar_dcor(x[lag:,i],x[:-lag,j]) for lag in range(1,6))
            expected=max(a,b)/(a+b)*np.sign(a-b)
            assert actual[i,j]==pytest.approx(expected,abs=1e-13)
    assert np.array_equal(np.diag(actual),np.zeros(4))
    assert np.allclose(actual,-actual.T)


def test_known_delayed_follower_is_oriented_from_leader_to_follower():
    rng=np.random.default_rng(2);leader=rng.normal(size=252)
    follower=np.r_[0.,leader[:-1]]+.01*rng.normal(size=252)
    matrix=distance_lead_lag_matrix(np.column_stack([leader,follower]),5)
    assert matrix[0,1]>0 and matrix[1,0]<0


def test_metric_scale_translation_and_stock_permutation_equivariance():
    rng=np.random.default_rng(4);x=rng.normal(size=(60,4))
    original=distance_lead_lag_matrix(x)
    altered=x*np.array([5.,2.,.5,10.])+np.array([1.,4.,3.,2.])
    assert np.allclose(original,distance_lead_lag_matrix(altered),atol=1e-12)
    order=[3,1,0,2]
    assert np.allclose(original[np.ix_(order,order)],distance_lead_lag_matrix(x[:,order]),atol=1e-12)


def test_rw_solver_handles_nonhermitian_row_scaling_with_real_similarity():
    s=np.array([[0.,2.,1.],[-2.,0.,.4],[-1.,-.4,0.]])
    row=1j*s/np.abs(s).sum(1)[:,None]
    assert not np.allclose(row,row.conj().T)
    projection,values,error=rw_projection(s,2)
    assert np.isrealobj(projection) and np.allclose(projection,projection.T)
    assert np.isrealobj(values) and error<1e-12


@pytest.mark.parametrize('bad',[np.array([[np.nan,0.],[1.,2.]]),np.ones((3,2))])
def test_missing_or_too_short_matrix_rejects(bad):
    with pytest.raises(ValueError):distance_lead_lag_matrix(bad)


def test_empty_relationship_graph_does_not_invent_clusters():
    with pytest.raises(ValueError,match='No directed'):
        rw_projection(np.zeros((12,12)))


def prediction_fixture():
    model=LeadLagClusterModel(clusters=3)
    model.symbols=['A.US','B.US','C.US'];model.labels=np.arange(3)
    model.edges=np.zeros((3,3));model.edges[1,0]=1
    model.theta=np.zeros((3,3));model.theta[1,0]=2
    data=pd.DataFrame({'A.US':.001,'B.US':.01,'C.US':-.02},index=pd.bdate_range('2023-01-02',periods=5))
    return model,data


def test_forecast_uses_leader_not_target_series():
    model,data=prediction_fixture();signed,raw=model.predict(data)
    assert raw[0]==pytest.approx(2*.01/3) and signed.tolist()==[1.,0.,0.]
    changed=data.copy();changed['A.US']=-100
    pd.testing.assert_series_equal(model.predict(changed)[0],signed)
    changed=data.copy();changed['B.US']=-.01
    assert model.predict(changed)[0]['A.US']==-1


def test_one_missing_leader_member_is_unknown_not_partial_average():
    model,data=prediction_fixture();data.iloc[0,1]=np.nan
    signed,_=model.predict(data)
    assert pd.isna(signed['A.US']) and signed['B.US']==0


def test_fit_is_deterministic_and_complete_under_declared_current_library():
    rng=np.random.default_rng(42);data=pd.DataFrame(rng.normal(size=(252,12))*.01,
                    index=pd.bdate_range('2021-01-01',periods=252),columns=[f'S{i}' for i in range(12)])
    a=LeadLagClusterModel(clusters=2).fit(data)
    b=LeadLagClusterModel(clusters=2).fit(data.copy())
    assert np.array_equal(a.labels,b.labels)
    assert np.array_equal(a.edges,b.edges)
    assert np.allclose(a.theta,b.theta,atol=1e-14,rtol=1e-12)
    pd.testing.assert_series_equal(a.predict(data.iloc[-5:])[0],b.predict(data.iloc[-5:])[0])
    x=pd.DataFrame(a.training_cluster_returns).ewm(span=4).mean().shift(1).fillna(0).to_numpy()
    for leading in range(2):
        for target in range(2):
            beta=np.linalg.lstsq(x[:,[leading]],a.training_cluster_returns[:,target],rcond=None)[0][0]
            assert beta==pytest.approx(a.theta[leading,target],abs=1e-12)


def test_registry_keeps_only_literal_source_signal_and_unknowns():
    dates=pd.bdate_range('2023-01-02',periods=2)
    value=pd.DataFrame([[-1,0,1,np.nan],[1,0,-1,2]],index=dates,columns=list('ABCD'))
    inputs={'close':pd.DataFrame(100.,index=dates,columns=value.columns),'lead_lag_cluster_signal':value}
    result=Registry().compute('core_lead_lag_cluster_signal',inputs)
    assert result.iloc[0,:3].tolist()==[-1,0,1] and result.iloc[:,3].isna().all()
