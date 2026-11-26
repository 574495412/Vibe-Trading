"""Native daily features/labels with exact monthly parity; no predictions/NAV."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from backtest.loaders.alpha158_model_inputs import daily_alpha158_inputs
from backtest.loaders.source_daily_price_labels import source_daily_price_labels
from src.factors.registry import Registry
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    p=read(HERE/'protocol.json');assert '14 passed'in(HERE/'tests_inputs_v2.log').read_text()
    for name,digest in p['inputs'].items():assert sha(name)==digest,name
    owners=[ROOT/name for name in ['agent/backtest/loaders/alpha158_model_inputs.py','agent/backtest/loaders/source_daily_price_labels.py','agent/src/factors/registry.py','agent/tests/test_daily_alpha158_inputs.py','agent/tests/test_source_daily_price_labels.py','agent/tests/test_alpha158_model_inputs.py']]
    owners += [HERE/'prepare_daily.py',HERE/'tests_inputs_v2.log',HERE/'protocol.json']
    frozen={str(x):sha(x)for x in owners}
    save(HERE/'daily_input_implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_daily_features=True,owners=frozen,inputs=p['inputs']))
    save(HERE/'initial_test_collection_error.json',dict(session_id=86227,actual_exit_code=2,error='Test fixture imported as unqualified test module under importlib collection;made self-contained before rerun',tests_executed=0,corrected_session_id=65729,corrected_exit_code=0,passed=14,new_features_before_correction=0))
    assert shutil.disk_usage(HERE).free>p['resources']['minimum_free_bytes']
    out=HERE/'runtime/daily_inputs';out.mkdir(parents=True,exist_ok=False)
    old=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features';monthly=panel(old/'baseline.csv');meta=read(old/'metadata.json')
    parent=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history';price=panel(parent/'price.csv');blocked=panel(parent/'nonordinary.csv')
    dates=price.index[(price.index>=monthly.index[0])&(price.index<pd.Timestamp('2026-09-30'))];codes=monthly.columns
    eligible=monthly.notna().reindex(dates,method='ffill');assert not eligible.isna().any().any()
    volume=panel(HERE.parent/'github_candidates_data_20261110_v2/runtime/restored_volume_v1/volume.csv').reindex(index=price.index,columns=codes)
    table=ds.dataset(HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet').to_table(columns=['historical_symbol','date']+['nominal_candidate_'+k for k in ['open','high','low','close']],filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas();table['date']=pd.to_datetime(table['date'])
    ohlc={k:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=codes).rename_axis(columns=None).astype(float)for k in ['open','high','low','close']};del table
    registry=Registry();seen=[]
    class ObservedRegistry:
        def get(self,name):return registry.get(name)
        def compute(self,name,data):
            value=registry.compute(name,data);seen.append(name)
            if len(seen)%10==0:print('NATIVE_DAILY_FACTOR',len(seen),name,flush=True)
            return value
    features=daily_alpha158_inputs(ohlc,price,volume,blocked,eligible,ObservedRegistry())
    assert len(features)==158 and list(features)==meta['feature_names']and len(seen)==154
    assert features['VWAP0'].isna().all().all()
    nbytes=len(dates)*len(codes)*len(features)*4
    assert shutil.disk_usage(HERE).free-nbytes>p['resources']['minimum_free_bytes']
    bank=np.lib.format.open_memmap(out/'features.npy',mode='w+',dtype=np.float32,shape=(len(dates),len(codes),len(features)))
    prior=np.load(old/'features.npz',allow_pickle=False);coverage={};parity=0;quant_error=0.
    for i,(name,frame)in enumerate(features.items()):
        values=frame.to_numpy(dtype=float);cast=values.astype(np.float32);assert np.array_equal(np.isfinite(values),np.isfinite(cast))
        bank[:,:,i]=cast;finite=np.isfinite(values)
        if finite.any():quant_error=max(quant_error,float(np.max(np.abs(cast[finite].astype(float)-values[finite])/np.maximum(np.abs(values[finite]),1e-30))))
        same=frame.reindex(monthly.index).to_numpy(dtype=np.float32);np.testing.assert_array_equal(same,prior[name].astype(np.float32));parity+=same.size
        coverage[name]=dict(finite=int(finite.sum()),stored_dtype='float32')
    bank.flush();del bank
    target=source_daily_price_labels(price,event_mask=blocked);labels=target['labels'].reindex(dates).where(eligible)
    labels.to_csv(out/'labels.csv');target['label_start'].reindex(dates).to_csv(out/'label_start.csv');target['label_end'].reindex(dates).to_csv(out/'label_end.csv')
    eligible.to_csv(out/'eligible.csv');monthly.reindex(dates,method='ffill').to_csv(out/'baseline_monthly_carried.csv')
    # Independent scalar endpoint checks on every admitted daily target.
    checked=0
    for day in dates:
        start=target['label_start'].loc[day];end=target['label_end'].loc[day];valid=labels.loc[day].notna()
        if valid.any():
            assert end in price.index
            np.testing.assert_allclose(labels.loc[day,valid],(price.loc[end]/price.loc[start]-1).loc[valid],atol=1e-14,rtol=1e-14);checked+=int(valid.sum())
    metadata=dict(dates=[str(d.date())for d in dates],symbols=list(codes),feature_names=list(features),shape=[len(dates),len(codes),158],dtype='float32',new_Registry_definitions=0,actual_Registry_feature_calls=len(seen),monthly_cast_parity_cells=parity,maximum_relative_quantization_error=quant_error,verified_daily_price_labels=checked,last_two_unavailable_label_rows_remain_unknown=bool(labels.iloc[-1].isna().all()),all_missing_fields=['VWAP0'],coverage=coverage,source_label_lags=[1,2],no_predictions_or_accounts=True)
    save(out/'metadata.json',metadata)
    for name,h in frozen.items():assert sha(name)==h,name
    save(HERE/'daily_inputs_prepared.json',dict(status='native_daily_inputs_complete',outputs={str(x):sha(x)for x in out.iterdir()if x.is_file()},**{k:metadata[k]for k in ['shape','monthly_cast_parity_cells','maximum_relative_quantization_error','verified_daily_price_labels','no_predictions_or_accounts']},goal_complete=False))
    print('NATIVE_DAILY_INPUTS_COMPLETE',metadata['shape'],'parity',parity,'labels',checked,flush=True)
if __name__=='__main__':main()
