"""Execute pinned source training methods as an independent synthetic oracle."""
from pathlib import Path
import ast,copy,json,sys
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
import torch
from src.quantlib.source_gru import SourceGRU,TrainingRobustNorm
from src.quantlib.session_sequence_learning import SessionSequences


def main():
    tree=ast.parse((HERE/'references/pytorch_gru_ts.py').read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name in ['GRU','GRUModel']]
    scope=dict(Model=object,nn=torch.nn,torch=torch,np=np,pd=pd,copy=copy)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'pinned_source_gru','exec'),scope)
    loader_tree=ast.parse((HERE/'references/loader.py').read_text())
    loader_scope=dict(QlibDataLoader=object)
    exec(compile(ast.Module(body=[n for n in loader_tree.body if isinstance(n,ast.ClassDef) and n.name=='Alpha158DL'],type_ignores=[]),'pinned_loader','exec'),loader_scope)
    source_names=loader_scope['Alpha158DL'].get_feature_config()[1]
    import yaml
    config=yaml.safe_load((HERE/'references/workflow.yaml').read_text())
    selected=config['data_handler_config']['infer_processors'][0]['kwargs']['col_list']
    from src.quantlib.source_gru import FEATURES
    assert tuple(n for n in source_names if n in selected)==FEATURES
    assert config['task']['model']['module_path']=='qlib.contrib.model.pytorch_gru_ts'
    rng=np.random.RandomState(17);bank=rng.normal(size=(85,4,20)).astype('float32');bank[8,2,3]=np.nan
    tc=np.array([[d,c] for d in range(19,60) for c in range(4)])
    vc=np.array([[d,c] for d in range(60,80) for c in range(4)])
    targets=lambda c:(bank[c[:,0],c[:,1],0]*.4-bank[c[:,0]-1,c[:,1],1]*.2).astype(float)
    train=SessionSequences(bank,tc,20,targets(tc));valid=SessionSequences(bank,vc,20,targets(vc));rows=bank[19:60].reshape(-1,20)
    local=SourceGRU(n_epochs=4,early_stop=2,batch_size=32).fit(train,valid,rows)
    # Oracle preprocessing computed from source equations independently.
    med=np.nanmedian(rows.astype(float),axis=0);scale=(np.nanmedian(abs(rows.astype(float)-med),axis=0)+1e-12)*1.4826
    np.testing.assert_array_equal(local.norm.median,med);np.testing.assert_array_equal(local.norm.scale,scale)
    data=np.nan_to_num(np.clip((bank.astype(float)-med)/scale,-3,3),nan=0).astype('float32')
    class SourceDataset:
        def __init__(self,coords,y):self.coords,self.y=coords,y
        def __len__(self):return len(self.coords)
        def __getitem__(self,i):
            day,code=self.coords[i];values=np.zeros((20,21),dtype=float)
            values[:,:20]=data[day-19:day+1,code];values[-1,-1]=self.y[i]
            return values,np.float64(1)
    loaders=[torch.utils.data.DataLoader(SourceDataset(c,y),batch_size=32,shuffle=i==0,num_workers=0,drop_last=True)
             for i,(c,y) in enumerate([(tc,train.targets),(vc,valid.targets)])]
    torch.manual_seed(0)
    reference=object.__new__(scope['GRU']);reference.GRU_model=scope['GRUModel'](d_feat=20,hidden_size=64,num_layers=2,dropout=0.)
    reference.device=torch.device('cpu');reference.loss='mse';reference.metric='loss'
    reference.train_optimizer=torch.optim.Adam(reference.GRU_model.parameters(),lr=.0002)
    best=-np.inf;wait=0;history=[];state=None
    for epoch in range(4):
        reference.train_epoch(loaders[0]);tl,ts=reference.test_epoch(loaders[0]);vl,vs=reference.test_epoch(loaders[1])
        history.append([tl,vl])
        if vs>best:best=vs;wait=0;state=copy.deepcopy(reference.GRU_model.state_dict())
        else:wait+=1
        if wait>=2:break
    np.testing.assert_array_equal(np.array(history),np.array([[r['train_mse'],r['valid_mse']] for r in local.history]))
    for k,v in state.items():np.testing.assert_array_equal(v.numpy(),local.model.state_dict()[k].numpy())
    reference.GRU_model.load_state_dict(state);reference.GRU_model.eval()
    with torch.no_grad():expected=reference.GRU_model(torch.from_numpy(data[vc[:,0,None]+np.arange(-19,1),vc[:,1,None]])).numpy()
    # Same batching for numerical backend reproducibility, not an IC tolerance.
    expected=[]
    with torch.no_grad():
        for start in range(0,len(vc),32):
            cc=vc[start:start+32];xx=data[cc[:,0,None]+np.arange(-19,1),cc[:,1,None]]
            expected.append(reference.GRU_model(torch.from_numpy(xx)).numpy().reshape(-1))
    np.testing.assert_array_equal(local.predict(valid),np.concatenate(expected))
    result=dict(status='source_training_conformance_passed',synthetic_only=True,real_stock_fits=0,
                source_classes_executed=['GRUModel','GRU.train_epoch','GRU.test_epoch','GRU.loss_fn','GRU.metric_fn'],
                epochs_exact=len(history),epoch_loss_values_exact=2*len(history),
                parameter_tensors_exact=len(state),parameter_values_exact=sum(x.numel() for x in state.values()),
                validation_predictions_exact=len(vc),normalizer_values_exact=40,
                source_Alpha158_field_order_exact=list(FEATURES),source_selected_fields=20,
                source_full_batch_drop_preserved=True,source_sample_axis_repair=True)
    (HERE/'source_conformance.json').write_text(json.dumps(result,indent=2)+'\n');print(result)

if __name__=='__main__':main()
