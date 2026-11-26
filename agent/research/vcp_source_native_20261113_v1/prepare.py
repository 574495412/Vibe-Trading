"""Native VCP features and compact source quotes; original control bytes linked."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml

from common import HERE,ROOT,read,save,sha
from backtest.loaders.vcp_inputs import vcp_daily_inputs


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json')
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE/'references/source',text=True).strip()==protocol['commit']
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime/inputs';out.mkdir(parents=True,exist_ok=False)
    parent=HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json'
    item=deepcopy(read(parent)['markets']['US'])
    for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
    assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
    p=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    price,blocked=panel(p/'price.csv'),panel(p/'nonordinary.csv')
    volume_receipt=HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json'
    vr=read(volume_receipt);assert sha(vr['panel'])==vr['panel_sha256']
    volume=panel(vr['panel']).reindex(index=price.index,columns=price.columns)
    nominal_path=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    names=['nominal_candidate_'+field for field in ['open','high','low','close']]
    nominal=ds.dataset(nominal_path).to_table(columns=['historical_symbol','date']+names,
            filter=ds.field('historical_symbol').isin([s[:-3] for s in price.columns])).to_pandas()
    nominal['date']=pd.to_datetime(nominal.date)
    ohlc={field:nominal.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+field)
          .rename(columns=lambda x:x+'.US').reindex(index=price.index,columns=price.columns)
          .rename_axis(columns=None).astype(float) for field in ['open','high','low','close']}
    spy_path=HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv'
    spy=panel(spy_path).close.reindex(price.index)
    deps={str(path):sha(path) for path in [parent,HERE/'protocol.json',p/'price.csv',p/'nonordinary.csv',
          volume_receipt,Path(vr['panel']),nominal_path,spy_path,Path(item['bridge']),Path(item['base_config']),Path(item['budget_path'])]}
    owners=[Path(__file__),HERE/'vcp_signal_engine.py',ROOT/'agent/backtest/loaders/vcp_inputs.py',
            ROOT/'agent/backtest/engines/cash_day_orders.py']
    deps.update({str(path):sha(path) for path in owners})
    save(out/'input_implementation_freeze.json',dict(dependencies=deps,financial_outcomes_observed=False))
    result=vcp_daily_inputs(ohlc,price,volume,blocked,spy)
    cut=price.index.get_loc(pd.Timestamp('2024-12-31'))+1
    truncated=vcp_daily_inputs({k:v.iloc[:cut] for k,v in ohlc.items()},price.iloc[:cut],volume.iloc[:cut],blocked.iloc[:cut],spy.iloc[:cut])
    altered={k:v.copy() for k,v in ohlc.items()}
    for frame in altered.values():frame.iloc[cut:]*=7
    later=price.copy();later.iloc[cut:]*=7
    changed=vcp_daily_inputs(altered,later,volume,blocked,spy)
    checked=0
    for key in result:
        pd.testing.assert_frame_equal(result[key].iloc[:cut],truncated[key],check_exact=True)
        pd.testing.assert_frame_equal(result[key].iloc[:cut],changed[key].iloc[:cut],check_exact=True)
        checked+=result[key].iloc[:cut].size
    baseline_bridge=yaml.safe_load(Path(item['bridge']).read_text())
    source_bridge=deepcopy(baseline_bridge)
    baseline_hashes={};source_hashes={};checks=[]
    for baseline_row,source_row in zip(baseline_bridge['sources'],source_bridge['sources'],strict=True):
        original=Path(baseline_row['path']);old=panel(original);symbol=baseline_row['symbol']
        baseline_dest=out/'baseline'/original.name;baseline_dest.parent.mkdir(exist_ok=True)
        os.link(original,baseline_dest);assert sha(baseline_dest)==sha(original)
        baseline_row['path']=str(baseline_dest);baseline_hashes[str(baseline_dest)]=sha(baseline_dest)
        source_frame=old[['open','high','low','close','volume']].copy()
        for field,values in result.items():
            source_frame['vcp_'+field]=(values[symbol].reindex(old.index).astype(float) if symbol in price else np.nan)
        dest=out/'source'/original.name;dest.parent.mkdir(exist_ok=True);source_frame.to_csv(dest)
        loaded=panel(dest);pd.testing.assert_frame_equal(loaded[old.columns[:0].tolist()+['open','high','low','close','volume']],old[['open','high','low','close','volume']],check_exact=True)
        source_row.update(path=str(dest),columns={'vcp_'+field:'vcp_'+field for field in result})
        source_hashes[str(dest)]=sha(dest);deps[str(original)]=sha(original)
        checks.append(dict(symbol=symbol,original_path=str(original),original_sha256=sha(original),
                           baseline_bytes_exact=True,source_ohlcv_exact=True))
    items={}
    for policy,bridge,hashes in [('baseline',baseline_bridge,baseline_hashes),('source',source_bridge,source_hashes)]:
        path=out/(policy+'_bridge.yaml');path.write_text(yaml.safe_dump(bridge,sort_keys=True))
        prepared=deepcopy(item);prepared.update(bridge=str(path),bridge_sha256=sha(path),input_hashes=hashes)
        items[policy]=prepared
    dates=price.index[(price.index>='2023-03-31')&(price.index<'2026-09-30')]
    assert len(dates)==877
    for key in result:result[key].loc[dates].to_parquet(out/(key+'.parquet'),compression='zstd')
    save(out/'quote_preservation.json',checks)
    save(out/'input_checks.json',dict(sessions=len(price),stocks=price.shape[1],decision_sessions=len(dates),
         candidate_setup_stockdays=int(result['setup'].loc[dates].sum().sum()),
         known_stockdays=int(result['known'].loc[dates].sum().sum()),
         future_perturbation_and_truncation_cells=checked,old_baseline_csvs_byte_exact=len(checks),
         source_ohlcv_exact=len(checks),pending_units='stable causal price units;convert using known completed current unit_scale',
         unknown_pending_policy='invalidate on missing or not-known252-session input;no forced price/volume fill'))
    save(out/'prepared.json',dict(markets=items,dependencies=deps,protocol_sha256=sha(HERE/'protocol.json')))
    assert deps=={path:sha(path) for path in deps}
    print('PREPARED',read(out/'input_checks.json'),flush=True)


if __name__=='__main__':main()
