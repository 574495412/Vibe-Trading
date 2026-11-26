import numpy as np
import pytest
from src.quantlib.session_sequence_learning import SessionSequences
from src.quantlib.source_gru import SourceGRU,TrainingRobustNorm,FEATURES,PARAMETERS


def torch_backend():
    torch=pytest.importorskip('torch')
    if torch.__version__!='2.6.0':pytest.skip('Source adapter pins Torch2.6.0')
    return torch


def samples():
    rng=np.random.RandomState(8);bank=rng.normal(size=(90,4,20)).astype('float32')
    bank[0,0,2]=np.nan
    train=np.array([[d,c] for d in range(19,65) for c in range(4)])
    valid=np.array([[d,c] for d in range(65,80) for c in range(4)])
    target=lambda rows:bank[rows[:,0],rows[:,1],0].astype(float)
    return (SessionSequences(bank,train,20,target(train)),SessionSequences(bank,valid,20,target(valid)),bank[19:65].reshape(-1,20))


def test_training_robust_norm_values_missing_and_no_mutation():
    rows=np.array([[1.,3.],[3.,3.],[5.,3.],[7.,np.nan]])
    norm=TrainingRobustNorm().fit(rows);before=rows.copy()
    np.testing.assert_allclose(norm.median,[4,3])
    np.testing.assert_allclose(norm.scale,[(2+1e-12)*1.4826,1e-12*1.4826])
    got=norm.transform(np.array([[-100.,np.nan],[100.,4.]]))
    np.testing.assert_array_equal(got,[[-3.,0.],[3.,3.]])
    np.testing.assert_array_equal(rows,before)
    with pytest.raises(ValueError,match='training'):TrainingRobustNorm().fit(np.full((3,20),np.nan))


def test_fixed_source_architecture_and_default_contract():
    m=SourceGRU(backend=torch_backend());net=m._build()
    assert net.rnn.input_size==20 and net.rnn.hidden_size==64 and net.rnn.num_layers==2
    assert net.rnn.dropout==0 and net.rnn.batch_first
    assert sum(p.numel() for p in net.parameters())==41537
    assert m.epochs==200 and m.patience==10 and m.batch_size==800
    assert len(FEATURES)==20 and PARAMETERS['lr']==.0002


def test_repeat_fit_selected_state_reload_and_last_single_prediction(tmp_path):
    torch=torch_backend();t,v,n=samples();old=t.bank.copy()
    first=SourceGRU(n_epochs=4,early_stop=2,batch_size=32,backend=torch).fit(t,v,n)
    second=SourceGRU(n_epochs=4,early_stop=2,batch_size=32,backend=torch).fit(t,v,n)
    np.testing.assert_array_equal(first.predict(v),second.predict(v))
    assert first.record['best_valid_mse']==min(row['valid_mse'] for row in first.history)
    assert first.record['train_remainder']==24 and first.record['valid_remainder']==28
    assert first.record['valid_full_batches']==1
    path=tmp_path/'model.pt';first.save(path);loaded=SourceGRU(backend=torch).load(path)
    np.testing.assert_array_equal(first.predict(v),loaded.predict(v))
    one=SessionSequences(t.bank,v.coordinates[-1:],20)
    assert loaded.predict(one).shape==(1,)
    changed=t.bank.copy();changed[80:]*=-777
    np.testing.assert_array_equal(first.predict(v),first.predict(SessionSequences(changed,v.coordinates,20)))
    np.testing.assert_array_equal(t.bank,old)


def test_model_rejects_missing_targets_insufficient_batches_and_wrong_columns():
    torch=torch_backend();t,v,n=samples()
    with pytest.raises(ValueError,match='field order'):SourceGRU(tuple(reversed(FEATURES)),backend=torch)
    with pytest.raises(ValueError,match='full-batch'):SourceGRU(backend=torch).fit(t,v,n)
    with pytest.raises(ValueError,match='fitted'):SourceGRU(backend=torch).predict(v)
