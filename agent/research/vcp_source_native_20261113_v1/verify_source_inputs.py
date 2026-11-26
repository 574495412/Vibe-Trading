"""Compare native daily setup inputs with quarantined pure source functions.

No foreign backtest, portfolio selection, account or strategy return is run.
"""
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from common import HERE,read,save,sha
from source_reference import reference_namespace


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    out=HERE/'runtime/inputs';prep=read(out/'prepared.json')
    for path,digest in prep['dependencies'].items():assert sha(path)==digest
    ns=reference_namespace(HERE/'references/source')
    p=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    price=panel(p/'price.csv');known=pd.read_parquet(out/'known.parquet')
    volume_receipt=read(HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json')
    volume=panel(volume_receipt['panel']).reindex(index=price.index,columns=price.columns)
    names=['nominal_candidate_'+field for field in ['high','low','close']]
    data=ds.dataset(HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet').to_table(
        columns=['historical_symbol','date']+names,
        filter=ds.field('historical_symbol').isin([s[:-3] for s in price.columns])).to_pandas()
    data['date']=pd.to_datetime(data.date)
    nominal={field:data.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+field)
             .rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=price.columns).astype(float)
             for field in ['high','low','close']}
    ratio=price/nominal['close'];high=nominal['high']*ratio;low=nominal['low']*ratio;shares=volume/ratio
    spy=panel(HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv').close.reindex(price.index)
    decisions=known.index;frames={};rs=pd.DataFrame(np.nan,index=decisions,columns=price.columns)
    for symbol in price:
        frame=pd.DataFrame(dict(Open=price[symbol],High=high[symbol],Low=low[symbol],Close=price[symbol],Volume=shares[symbol]))
        frames[symbol]=ns['_prepare'](frame,spy)
        rs[symbol]=frames[symbol]['rs_score'].reindex(decisions).where(known[symbol])
    percentile=rs.rank(axis=1,pct=True)*100
    market=spy.gt(spy.rolling(200,min_periods=200).mean())
    native={key:pd.read_parquet(out/(key+'.parquet')) for key in ['setup','pivot','stop','tight','dry','rs','ma200','avgvol','volume']}
    for key,expected in [('rs',rs),('volume',shares.reindex(decisions)),('avgvol',shares.rolling(50,min_periods=50).mean().reindex(decisions))]:
        np.testing.assert_allclose(native[key],expected,rtol=1e-12,atol=1e-9,equal_nan=True)
    checks=positives=0;max_error=0.
    expected_setup=pd.DataFrame(False,index=decisions,columns=price.columns)
    for symbol,frame in frames.items():
        gate=(known[symbol]&frame.base_ok.reindex(decisions)&percentile[symbol].ge(70)&market.reindex(decisions))
        nominal_ma=(frame.ma_trail/ratio[symbol]).reindex(decisions)
        # Native masks OHLC/volume-invalid rows;compare exact known support only.
        mask=known[symbol]&nominal_ma.notna()
        np.testing.assert_allclose(native['ma200'][symbol][mask],nominal_ma[mask],rtol=1e-12,atol=1e-9)
        for day in gate.index[gate]:
            i=frame.index.get_loc(day);result=ns['analyse_vcp'](frame.iloc[i-129:i+1])
            okay=(result.is_vcp and result.pivot>frame.at[day,'Close']
                  and result.pivot<=frame.at[day,'Close']*1.15 and 0<result.stop<result.pivot)
            expected_setup.at[day,symbol]=okay;checks+=1
            if okay:
                positives+=1
                for key,value in [('pivot',result.pivot),('stop',result.stop),('tight',result.final_range_pct),('dry',result.recent_vol_ratio)]:
                    error=abs(native[key].at[day,symbol]-value);max_error=max(max_error,error)
                    assert error<1e-10
        if checks and checks%1000<sum(gate):print('CHECKED',symbol,checks,positives,flush=True)
    pd.testing.assert_frame_equal(native['setup'],expected_setup,check_exact=True)
    save(HERE/'source_input_verification.json',dict(
        quarantined_source_pure_setup_checks=checks,exact_positive_setups=positives,
        complete_setup_panel_cells=int(expected_setup.size),maximum_pattern_term_error=max_error,
        source_account_simulation_run=False,native_primary_features=True,
        source_indicators_and_known_mask_reconciled=True,new_accounts=0,new_benches=0))
    print('SOURCE_INPUTS_EXACT',checks,positives,max_error,flush=True)


if __name__=='__main__':main()
