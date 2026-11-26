"""One real full-size retrain using archived Qlib GRU.fit verbatim.

Source SDK services are narrowly stubbed; architecture, train/test/fit/loss and
early stopping execute the pinned source AST. Native chronological data and
processor adaptations remain explicit. This is a reproducibility audit, not
another candidate, factor test, or return account.
"""
from pathlib import Path
from types import SimpleNamespace
import ast,copy,json,sys,time
import numpy as np
import pandas as pd
from freeze import HERE,read,save,sha
from audit_models import independent_inputs,partition
sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
import torch


class PairDataset:
    def __init__(self,*datasets):self.datasets=datasets
    def __len__(self):return len(self.datasets[0])
    def __getitem__(self,i):return tuple(d[i] for d in self.datasets)


class Logger:
    def info(self,message,*args):
        if args:message=message%args
        print('ACTUAL_PINNED_SOURCE',message,flush=True)


def main():
    assert not(HERE/'source_stock_refit.json').exists()
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    index,codes,names,bank,eligible,labels,ends,target=independent_inputs()
    first=read(HERE/'runtime/models/fit_records.json')[0];assert first['decision']=='2023-03-31'
    td,vd,(tc,ty),(vc,vy),normalizer=partition(pd.Timestamp(first['decision']),index,bank,eligible,ends,target)
    med=np.nanmedian(normalizer.astype(float),axis=0);scale=(np.nanmedian(abs(normalizer.astype(float)-med),axis=0)+1e-12)*1.4826
    data=np.nan_to_num(np.clip((bank[:vc[:,0].max()+1].astype(float)-med)/scale,-3,3),nan=0).astype('float32')
    class Segment:
        empty=False
        def __init__(self,coordinates,targets):self.coordinates,self.targets=coordinates,targets
        def __len__(self):return len(self.targets)
        def config(self,**kwargs):assert kwargs==dict(fillna_type='ffill+bfill')
        def __getitem__(self,i):
            day,code=self.coordinates[i];row=np.zeros((20,21),dtype=float)
            row[:,:20]=data[day-19:day+1,code];row[-1,-1]=self.targets[i]
            return row
    segments=dict(train=Segment(tc,ty),valid=Segment(vc,vy))
    class Dataset:
        def prepare(self,name,**kwargs):
            assert kwargs==dict(col_set=['feature','label'],data_key='learn')
            return segments[name]
    tree=ast.parse((HERE/'references/pytorch_gru_ts.py').read_text())
    classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name in ['GRU','GRUModel']]
    scope=dict(Model=object,np=np,pd=pd,copy=copy,torch=torch,nn=torch.nn,DataLoader=torch.utils.data.DataLoader,
        DataHandlerLP=SimpleNamespace(DK_L='learn'),ConcatDataset=PairDataset,Reweighter=object,get_or_create_path=lambda p:str(p))
    exec(compile(ast.Module(body=classes,type_ignores=[]),'pinned_source_GRU_fullfit','exec'),scope)
    torch.manual_seed(0);np.random.seed(0)
    model=object.__new__(scope['GRU']);model.GRU_model=scope['GRUModel'](d_feat=20,hidden_size=64,num_layers=2,dropout=0.)
    model.device=torch.device('cpu');model.logger=Logger();model.batch_size=800;model.n_jobs=0
    model.n_epochs=200;model.early_stop=10;model.loss='mse';model.metric='loss';model.fitted=False
    model.train_optimizer=torch.optim.Adam(model.GRU_model.parameters(),lr=.0002)
    out=HERE/'runtime/source_stock_refit';out.mkdir();history={};started=time.monotonic()
    model.fit(Dataset(),evals_result=history,save_path=out/'source_state.pt')
    primary=torch.load(first['model_path'],map_location='cpu',weights_only=False)
    for key,state in primary['state'].items():np.testing.assert_array_equal(state.numpy(),model.GRU_model.state_dict()[key].numpy())
    np.testing.assert_array_equal(-np.asarray(history['train']),[r['train_mse'] for r in primary['history']])
    np.testing.assert_array_equal(-np.asarray(history['valid']),[r['valid_mse'] for r in primary['history']])
    result=dict(status='actual_source_fullsize_fit_exact',decision=first['decision'],audit_real_refits=1,new_candidates=0,
        source_fit_executed_verbatim=True,native_data_processor_differences_retained=True,
        train_rows=len(tc),valid_rows=len(vc),epochs_exact=len(history['valid']),
        source_train_valid_losses_exact=2*len(history['valid']),source_parameter_values_exact=41537,
        source_parameter_tensors_exact=len(primary['state']),elapsed_seconds=time.monotonic()-started,
        actual_accounts=0,actual_benches=0,source_state_sha256=sha(out/'source_state.pt'))
    save(HERE/'source_stock_refit.json',result);print('FULLSIZE_PINNED_SOURCE_EXACT',result,flush=True)

if __name__=='__main__':main()
