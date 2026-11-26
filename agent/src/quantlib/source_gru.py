"""Local statistical adapter of pinned Qlib pytorch_gru_ts (MIT).

Copyright (c) Microsoft Corporation. Source architecture/training mechanics
adapted under MIT; source attribution and differences in source_gru.md.
This module supplies forecasts only, never holdings, fills or account returns.
Torch is optional and imported only on model construction.
"""
from copy import deepcopy
from importlib import import_module
import numpy as np
from src.quantlib.session_sequence_learning import SessionSequences
from src.quantlib.annual_forest import array_digest

FEATURES = ('KLEN','KLOW','ROC60','STD5','RSQR5','RSQR10','RSQR20','RSQR60',
            'RESI5','RESI10','CORR5','CORR10','CORR20','CORR60','CORD5',
            'CORD10','CORD60','VSTD5','WVMA5','WVMA60')
PARAMETERS = dict(d_feat=20,hidden_size=64,num_layers=2,dropout=0.,n_epochs=200,
                  lr=.0002,early_stop=10,batch_size=800,loss='mse',metric='loss',
                  optimizer='adam',gradient_clip_value=3.,steps=20,
                  device='cpu',threads=2,workers=0,seed=0,torch_version='2.6.0')


class TrainingRobustNorm:
    def fit(self, rows):
        rows=np.asarray(rows)
        if rows.ndim!=2 or not len(rows) or np.isinf(rows).any() or not np.isfinite(rows).any(axis=0).all():
            raise ValueError('Observed training normalization rows per field required')
        # Source float32 featurebank is an explicit local storage adaptation.
        # Compute statistics in float64, then cast only processed model inputs.
        rows=rows.astype(np.float64)
        self.median=np.nanmedian(rows,axis=0)
        self.scale=(np.nanmedian(np.abs(rows-self.median),axis=0)+1e-12)*1.4826
        return self

    def transform(self, values):
        if not hasattr(self,'median'):raise ValueError('Training-fitted processor required')
        values=np.asarray(values)
        if values.shape[-1]!=len(self.median) or np.isinf(values).any():raise ValueError('Aligned finite-or-NaN fields required')
        return np.nan_to_num(np.clip((values.astype(np.float64)-self.median)/self.scale,-3,3),nan=0).astype(np.float32)


class _SequenceDataset:
    """Torch supports vectorized __getitems__; only one batch is materialized."""
    def __init__(self, sequences, torch):self.sequences,self.torch=sequences,torch
    def __len__(self):return len(self.sequences)
    def __getitems__(self, indices):
        return (self.torch.from_numpy(self.sequences.batch(indices)),
                self.torch.from_numpy(self.sequences.targets[np.asarray(indices)]))
    def __getitem__(self, index):
        x,y=self.__getitems__([index]);return x[0],y[0]


def _already_batched(batch):return batch


class SourceGRU:
    def __init__(self, feature_names=FEATURES, *, n_epochs=200, early_stop=10, batch_size=800, backend=None):
        if tuple(feature_names)!=FEATURES:raise ValueError('Exact source FilterCol/Alpha158 field order required')
        if any(type(v) is not int or v<1 for v in [n_epochs,early_stop,batch_size]):raise ValueError('Positive epochs/patience/batch required')
        self.torch=backend if backend is not None else import_module('torch')
        if self.torch.__version__!='2.6.0':raise ValueError('Pinned Torch2.6.0 CPU backend required')
        self.epochs,self.patience,self.batch_size=n_epochs,early_stop,batch_size
        self.model=None;self.norm=TrainingRobustNorm();self.record=None;self.history=[]

    def _build(self):
        torch=self.torch
        class Network(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.rnn=torch.nn.GRU(20,64,2,batch_first=True,dropout=0.)
                self.fc_out=torch.nn.Linear(64,1)
            def forward(self,x):
                output,_=self.rnn(x)
                # Source squeeze() is scalar at N=1; preserve the sample axis.
                return self.fc_out(output[:,-1,:]).squeeze(-1)
        return Network()

    def fit(self, train, valid, normalizer_rows, *, epoch_callback=None):
        if (not isinstance(train,SessionSequences) or not isinstance(valid,SessionSequences)
            or train.bank is not valid.bank or train.steps!=20 or valid.steps!=20
            or train.bank.shape[-1]!=20 or train.targets is None or valid.targets is None
            or min(len(train),len(valid))<self.batch_size
            or train.coordinates[:,0].max()>=valid.coordinates[:,0].min()):
            raise ValueError('Separated chronological full-batch source sequences required')
        torch=self.torch;torch.set_num_threads(2);torch.manual_seed(0)
        torch.use_deterministic_algorithms(True)
        self.norm.fit(normalizer_rows)
        # Only past training/validation context is preprocessed during fitting.
        bank=self.norm.transform(train.bank[:valid.coordinates[:,0].max()+1])
        datasets=[SessionSequences(bank,s.coordinates,20,s.targets) for s in [train,valid]]
        loaders=[torch.utils.data.DataLoader(_SequenceDataset(s,torch),batch_size=self.batch_size,
                 shuffle=i==0,num_workers=0,drop_last=True,collate_fn=_already_batched) for i,s in enumerate(datasets)]
        self.model=self._build();optimizer=torch.optim.Adam(self.model.parameters(),lr=.0002)
        best=float('inf');wait=0;best_state=None;best_epoch=None;self.history=[]
        def evaluate(loader):
            self.model.eval();losses=[]
            with torch.no_grad():
                for x,y in loader:
                    losses.append(float(((self.model(x.float())-y)**2).mean()))
            return float(np.mean(losses))
        for epoch in range(self.epochs):
            self.model.train()
            for x,y in loaders[0]:
                loss=((self.model(x.float())-y)**2).mean()
                if not torch.isfinite(loss):raise ValueError('Nonfinite model loss; no fallback')
                optimizer.zero_grad();loss.backward()
                torch.nn.utils.clip_grad_value_(self.model.parameters(),3.)
                optimizer.step()
            train_loss=evaluate(loaders[0]);valid_loss=evaluate(loaders[1])
            if not np.isfinite([train_loss,valid_loss]).all():raise ValueError('Nonfinite validation loss')
            improved=valid_loss<best
            if improved:
                best=valid_loss;wait=0;best_epoch=epoch;best_state=deepcopy(self.model.state_dict())
            else:wait+=1
            row=dict(epoch=epoch,train_mse=train_loss,valid_mse=valid_loss,best_epoch=best_epoch,nonimproving_epochs=wait)
            self.history.append(row)
            if epoch_callback is not None:epoch_callback(dict(row))
            if wait>=self.patience:break
        if best_state is None:raise ValueError('No finite selected state')
        self.model.load_state_dict(best_state);self.model.eval()
        self.record=dict(parameters={**PARAMETERS,'n_epochs':self.epochs,'early_stop':self.patience,'batch_size':self.batch_size},
            best_epoch=best_epoch,epochs_completed=len(self.history),best_valid_mse=best,
            training_rows=len(train),validation_rows=len(valid),
            train_full_batches=len(loaders[0]),valid_full_batches=len(loaders[1]),
            train_remainder=len(train)%self.batch_size,valid_remainder=len(valid)%self.batch_size,
            normalizer_rows=len(normalizer_rows),normalizer_median=self.norm.median.tolist(),normalizer_scale=self.norm.scale.tolist(),
            normalizer_input_sha256=array_digest(normalizer_rows),train_y_sha256=array_digest(train.targets),
            valid_y_sha256=array_digest(valid.targets),train_coordinates_sha256=array_digest(train.coordinates),
            valid_coordinates_sha256=array_digest(valid.coordinates),restored_best_state=True,
            parameter_count=sum(p.numel() for p in self.model.parameters()),backend='torch2.6.0/cpu/2threads/deterministic')
        return self

    def predict(self, sequences):
        if self.record is None:raise ValueError('Model must be fitted')
        if not isinstance(sequences,SessionSequences) or sequences.steps!=20 or sequences.bank.shape[-1]!=20:
            raise ValueError('Exact source20x20 sequences required')
        values=[];self.model.eval()
        with self.torch.no_grad():
            for start in range(0,len(sequences),self.batch_size):
                x=self.norm.transform(sequences.batch(np.arange(start,min(start+self.batch_size,len(sequences)))))
                values.append(self.model(self.torch.from_numpy(x)).cpu().numpy())
        result=np.concatenate(values)
        if result.shape!=(len(sequences),) or not np.isfinite(result).all():raise ValueError('Finite vector predictions required')
        return result

    def save(self,path):
        if self.record is None:raise ValueError('Model must be fitted')
        self.torch.save(dict(state=self.model.state_dict(),median=self.norm.median,scale=self.norm.scale,
                            record=self.record,history=self.history),path)

    def load(self,path):
        payload=self.torch.load(path,map_location='cpu',weights_only=False)
        self.model=self._build();self.model.load_state_dict(payload['state']);self.model.eval()
        self.norm.median=np.asarray(payload['median']);self.norm.scale=np.asarray(payload['scale'])
        self.record=payload['record'];self.history=payload['history'];return self
