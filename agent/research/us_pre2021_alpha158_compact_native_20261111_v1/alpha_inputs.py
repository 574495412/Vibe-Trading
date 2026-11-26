"""Native Registry features from cached references; no portfolio simulation."""
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from src.factors.registry import Registry
from common import HERE,read,save,sha
from learner import ALPHA158

VOLUME={'qlib158_wvma20','qlib158_vma20','qlib158_corr20','qlib158_cord20'}

def build(cohort,dates,codes,eligible,protocol):
    deps={};registry=Registry()
    if cohort=='early':
        close_path=Path(protocol['inputs']['early_close']['path'])
        review=read(protocol['inputs']['early_volume_review']['path']);bridge=Path(review['bridge_path'])
        assert sha(bridge)==review['bridge_sha256']
    else:
        manifest=read(protocol['inputs']['later_manifest']['path']);close_path=Path(manifest['reference_path']);bridge=Path(manifest['bridge'])
        assert sha(bridge)==manifest['bridge_sha256']
    deps[str(close_path)]=sha(close_path);deps[str(bridge)]=sha(bridge)
    close=pd.read_csv(close_path,index_col=0,parse_dates=True,float_precision='round_trip').reindex(columns=codes)
    # The late reference begins in2020, but its independently sourced nominal
    # volume epoch begins2022-12-30. Earlier volume stays unknown, unspliced.
    volume=pd.DataFrame(np.nan,index=close.index,columns=codes)
    for entry in yaml.safe_load(bridge.read_text())['sources']:
        symbol=entry['symbol']
        if symbol not in volume:continue
        path=Path(entry['path']);deps[str(path)]=sha(path)
        frame=pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
        volume[symbol]=frame['volume'].reindex(close.index)
    prices=close.where(np.isfinite(close)&close.gt(0));vol=volume.where(np.isfinite(volume)&volume.ge(0))
    panel=dict(close=prices,volume=vol);pivot=dates[len(dates)//2]
    changed=dict(close=prices.copy(),volume=vol.copy())
    changed['close'].loc[prices.index>pivot]*=11
    changed['volume'].loc[vol.index>pivot]*=17
    results={};coverage={}
    for name in ALPHA158:
        raw=registry.compute(name,panel)
        window=61 if name=='qlib158_roc60' else 60 if name=='qlib158_std60' else 21 if name=='qlib158_roc20' or name in VOLUME else 20
        complete=prices.notna().rolling(window,min_periods=window).sum().eq(window)
        if name in VOLUME:complete &= vol.notna().rolling(21,min_periods=21).sum().eq(21)&vol.gt(0)
        raw=raw.where(complete).reindex(dates).where(eligible)
        other=registry.compute(name,changed).where(complete).reindex(dates).where(eligible)
        pd.testing.assert_frame_equal(raw.loc[:pivot],other.loc[:pivot],check_exact=True)
        results[name]=raw;coverage[name]=dict(observed=int(raw.notna().sum().sum()),eligible=int(eligible.sum().sum()),missing=int((raw.isna()&eligible).sum().sum()),first_decision_observed=int(raw.iloc[0].notna().sum()))
    out=HERE/'runtime'/('features_'+cohort);out.mkdir(parents=True,exist_ok=False)
    for name,frame in results.items():
        path=out/(name+'.csv');frame.to_csv(path);deps[str(path)]=sha(path)
    save(out/'input_verification.json',dict(cohort=cohort,source_dependencies=deps,coverage=coverage,future_price_and_volume_perturbation_past_invariant=True,volume_epoch=str(vol.dropna(how='all').index[0].date()),new_market_requests=0))
    return results,deps
