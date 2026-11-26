"""Original native cached Registry fields and154actual FA component spreads."""
from pathlib import Path
import os,json,shutil
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from common import HERE,ROOT,read,save,sha,panel
from src.factors.registry import Registry
from backtest.loaders.next_month_price_labels import next_month_price_returns
from src.quantlib.factor_momentum import diagnostic_group_spread


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    for k,path in paths.items():assert sha(path)==p['inputs'][k]['sha256'],path
    for path,digest in read(HERE/'implementation_freeze_v2.json')['files'].items():assert sha(path)==digest,path
    receipt=read(paths['feature_receipt'])
    for path,digest in receipt['outputs'].items():assert sha(path)==digest,path
    registry=Registry()
    for name,meta in receipt['native_registry_metadata'].items():
        current=registry.get(name).meta
        assert meta.get('nullable_columns',[])==current.get('nullable_columns',[])==[],name
        assert {k:v for k,v in current.items()if k!='nullable_columns'}=={k:v for k,v in meta.items()if k!='nullable_columns'},name
    base=panel(paths['baseline68']);dates=base.index;codes=base.columns
    assert base.shape==(68,495)
    prices=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas()
    prices['date']=pd.to_datetime(prices.date)
    index=panel(paths['volume']).index;index=index[index<=pd.Timestamp('2026-09-30')]
    close=prices.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=index,columns=codes).rename_axis(columns=None).astype(float)
    del prices
    mask=pd.DataFrame(False,index=index,columns=codes)
    for event in read(paths['base_config'])['us_corporate_actions']:
        if event['kind']in {'dividend','cash_dividend'}or event['symbol']not in codes:continue
        day=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
        if index[0]<=day<=index[-1]:mask.at[index[index.searchsorted(day)],event['symbol']]=True
    prepared=next_month_price_returns(close,dates,event_mask=mask)
    labels=prepared['returns'].where(panel(paths['old_label_mask68']).notna())
    reference=panel(paths['corrected_labels42']);current=labels.reindex(reference.index)
    common=reference.notna()&current.notna()
    assert ((reference-current).abs().where(common).fillna(0)<1e-12).all().all()
    out=HERE/'runtime';out.mkdir()
    labels.to_csv(out/'component_labels.csv');save(out/'label_windows.json',prepared['windows'])
    save(HERE/'label_readback.json',dict(component_months=68,component_price_only_cells=int(labels.notna().sum().sum()),
        matched_existing42price_only_cells=int(common.sum().sum()),existing42overlap_exact=True,
        existing42acceptance_labels_unchanged=True,maximum_price_session=str(index[-1].date()),
        quote_grid_sessions=len(index),all_cash_dividends_excluded=True))
    os.environ.update(VIBE_TRADING_HOME=str(out/'home'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    reset_env_config();receipts=[];spreads={};hashes={}
    with np.load(paths['features'])as archive:
        assert set(p['features'])<=set(archive.files)and len(p['features'])==154
        for i,name in enumerate(p['features'],1):
            if shutil.disk_usage(HERE).free<p['storage']['minimum_free_bytes']:raise RuntimeError('Frozen storage floor;unattempted components unknown')
            identifier='qlib158_'+name.lower();assert identifier in p['Registry_ids']
            frame=pd.DataFrame(archive[name],index=dates,columns=codes)
            target=out/'components'/name;target.mkdir(parents=True)
            frame.to_csv(target/'factor.csv')
            # Immutable, shared labels; no154copies and no writer touches link.
            (target/'returns.csv').hardlink_to(out/'component_labels.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(target/'factor.csv'),return_csv=str(target/'returns.csv'),output_dir=str(target/'analysis'),n_groups=5))
            receipts.append(dict(feature=name,Registry_id=identifier,result=result));save(out/'component_receipts.json',receipts)
            assert result['status']=='ok',result
            equity=panel(target/'analysis/group_equity.csv')
            assert equity.index.equals(dates)and equity.shape==(68,5)
            spreads[name]=diagnostic_group_spread(equity)
            for path in [target/'factor.csv',target/'returns.csv',target/'analysis/group_equity.csv']:hashes[str(path)]=sha(path)
            if i%25==0:print('NATIVE_COMPONENT_FA',i,flush=True)
    pd.DataFrame(spreads,index=dates).to_csv(out/'diagnostic_spreads.csv')
    save(out/'component_output_hashes.json',hashes)
    save(HERE/'component_completion.json',dict(actual_native_factor_analysis_calls=len(receipts),existing_Registry_metadata_bindings=154,
        newly_recomputed_Registry_features=0,exact_reused_native_Registry_cache=True,diagnostic_spreads_not_funded_accounts=True,
        actual_benches=0,new_accounts=0,goal_complete=False))
    print('COMPONENTS_COMPLETE',len(receipts),flush=True)


if __name__=='__main__':main()
