"""Actual daily native-input future/prefix and as-of eligibility reconciliation."""
from prepare_daily import HERE,ROOT,read,save,sha,panel,np,pd,ds,Registry,daily_alpha158_inputs
def main():
    source=HERE/'runtime/daily_inputs';meta=read(source/'metadata.json');dates=pd.DatetimeIndex(meta['dates']);codes=pd.Index(meta['symbols']);bank=np.load(source/'features.npy',mmap_mode='r')
    original=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features';monthly=panel(original/'baseline.csv');eligible=panel(source/'eligible.csv');carried=panel(source/'baseline_monthly_carried.csv')
    for day in dates:
        past=monthly.loc[:day];assert len(past)>0
        pd.testing.assert_series_equal(eligible.loc[day],past.iloc[-1].notna(),check_names=False)
        pd.testing.assert_series_equal(carried.loc[day],past.iloc[-1],check_names=False,check_exact=True)
    parent=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history';price=panel(parent/'price.csv');blocked=panel(parent/'nonordinary.csv');volume=panel(HERE.parent/'github_candidates_data_20261110_v2/runtime/restored_volume_v1/volume.csv').reindex(index=price.index,columns=codes)
    t=ds.dataset(HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet').to_table(columns=['historical_symbol','date']+['nominal_candidate_'+k for k in ['open','high','low','close']],filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas();t['date']=pd.to_datetime(t['date'])
    ohlc={k:t.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=codes).rename_axis(columns=None).astype(float)for k in ['open','high','low','close']};del t
    cutoff=pd.Timestamp('2024-12-16');prefix=dates[dates<=cutoff];count=0
    for mode in ['actual_future_perturbation','actual_source_prefix']:
        if mode=='actual_future_perturbation':
            fields={k:f.copy()for k,f in ohlc.items()};p=price.copy();v=volume.copy();b=blocked.copy()
            for f in fields.values():f.loc[f.index>cutoff]*=11
            p.loc[p.index>cutoff]*=7;v.loc[v.index>cutoff]*=13;b.loc[b.index>cutoff]=True
        else:fields={k:f.loc[:cutoff]for k,f in ohlc.items()};p=price.loc[:cutoff];v=volume.loc[:cutoff];b=blocked.loc[:cutoff]
        result=daily_alpha158_inputs(fields,p,v,b,eligible.loc[prefix],Registry())
        for i,name in enumerate(meta['feature_names']):
            np.testing.assert_array_equal(result[name].to_numpy(dtype=np.float32),bank[:len(prefix),:,i]);count+=result[name].size
        del result,fields,p,v,b
        print('DAILY_INPUT_CAUSAL_AUDIT',mode,len(prefix),flush=True)
    save(HERE/'daily_input_causal_verification.json',dict(status='actual_daily_primary_input_prefix_exact',cutoff=str(cutoff.date()),source_is_midmonth=True,actual_future_OHLC_price_volume_event_perturbation=True,actual_source_truncation=True,primary_float32_cells_compared=count,daily_eligibility_rows_reconciled=len(dates),comparison_includes_UNKNOWN=True,future_label_values_not_used_in_inputs=True,new_predictions_or_accounts=0))
if __name__=='__main__':main()
