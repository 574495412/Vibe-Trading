"""Batch existing inputs and frozen native response replay; no new downloads."""
import os
os.environ['VIBE_TRADING_DATA_CACHE']='false'
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import requests
import yaml
from backtest.loaders import sina_loader as sina
from common import HERE,STUDIES,PRIOR,read,save,sha


def main():
    protocol=read(HERE/'protocol.json')
    for path,digest in protocol['source_hashes'].items():assert sha(path)==digest,path
    out=HERE/'runtime/data_v1';out.mkdir(parents=True,exist_ok=False)
    contract=read(STUDIES/'us_pre2021_return_panel_20261111_v1/protocol.json')
    mapping=contract['mapping'];labels=[r['label'] for r in mapping.values()]
    predicate=ds.field('ticker').isin(labels)&(ds.field('date')>=datetime(2020,1,1))&(ds.field('date')<datetime(2026,11,7))
    raw=ds.dataset(contract['source'],format='parquet').to_table(filter=predicate).to_pandas()
    raw['date']=pd.DatetimeIndex(raw.date).as_unit('ns')
    assert not raw.duplicated(['ticker','date']).any()
    raw.to_parquet(out/'publisher_subset.parquet',index=False)
    groups={s:g.set_index('date').sort_index() for s,g in raw.groupby('ticker')}
    features={s+'.US':groups[r['label']].adj_close.loc[:'2026-09-30'] for s,r in mapping.items()}
    pd.DataFrame(features).sort_index().to_csv(out/'published_total_return_candidates.csv',index_label='date')
    nominal=pd.read_parquet(STUDIES/'broad_price_units_20261105_v1/nominal_price_candidates.parquet')
    nominal['date']=pd.to_datetime(nominal.date)
    ng={s:g.set_index('date').sort_index() for s,g in nominal.groupby('historical_symbol')}
    package={str(g.package_label.iloc[0]):s for s,g in ng.items()}
    roots=[STUDIES/name/'runtime' for name in ['us_pre2021_security_continuity_20261111_v1','us_pre2021_terminal_events_20261111_v1']]
    rawdirs=[p for root in roots for p in root.iterdir() if p.is_dir()]
    entries=[];review=[];source_hashes=dict(protocol['source_hashes'])
    for symbol,record in mapping.items():
        row=dict(symbol=symbol,publisher_label=record['label'])
        matching=symbol if symbol in ng else record['label'] if record['label'] in ng else package.get(record['label'])
        if matching:
            g=ng[matching].loc['2022-12-30':'2026-09-30']
            assert g.error.isna().all(),symbol
            frame=g[['nominal_candidate_'+k for k in ['open','high','low','close']]].astype(float).copy()
            frame.columns=['open','high','low','close']
            pub=groups[record['label']].reindex(frame.index)
            factor=g.unit_factor_numerator.astype(float)/g.unit_factor_denominator.astype(float)
            frame['volume']=pub.volume.where(~pub.source.eq('yahoo'),pub.volume/factor)
            row.update(source='existing_conditional_nominal_panel',historical_source_symbol=matching)
        else:
            frame=None
            for provider in dict.fromkeys([symbol,record['label']]):
                candidates=[d/(provider+'.jsonp') for d in rawdirs if (d/(provider+'.jsonp')).exists()]
                for path in candidates:
                    response=requests.Response();response._content=path.read_bytes();response.status_code=200;response.encoding='utf-8'
                    try:
                        with patch.object(sina,'throttled_get',return_value=response):
                            value=sina.DataLoader().fetch([provider+'.US'],'2022-12-30','2026-09-30',interval='1D').get(provider+'.US')
                        if value is not None and not value.empty:
                            frame=value;row.update(source='frozen_response_native_replay',provider_symbol=provider,raw_path=str(path),raw_sha256=sha(path))
                            source_hashes[str(path)]=sha(path)
                            break
                    except Exception as error:row.setdefault('replay_failures',[]).append(dict(path=str(path),error=repr(error)))
                if frame is not None:break
            if frame is None:
                g=groups[record['label']]
                adjustment=g.stock_splits.where(g.stock_splits.gt(0),1.)
                future=adjustment.iloc[::-1].cumprod().iloc[::-1]/adjustment
                factor=future.where(g.source.eq('yahoo'),1.)
                frame=g[['open','high','low','close']].mul(factor,axis=0)
                frame['volume']=g.volume/factor
                frame=frame.loc['2022-12-30':'2026-09-30']
                row.update(source='conditional_publisher_quote_units',normalization='Provider split/adjustment history reverses quote normalization only, not legal shareholder quantities')
        row.update(rows=len(frame),first=str(frame.index[0].date()) if len(frame) else None,last=str(frame.index[-1].date()) if len(frame) else None)
        if not frame.empty:
            path=out/(symbol+'.csv');frame.to_csv(path,index_label='date')
            entries.append(dict(symbol=symbol+'.US',type='csv',path=str(path),columns={}))
            row.update(path=str(path),sha256=sha(path))
        else:row['status']='no_quote_in_later_account_window'
        review.append(row)
    # Reuse the latest existing native corporate-action configuration and its execution children.
    late=read(STUDIES/'equity_risk_weights_native_20261111_v1/runtime/inputs_corrected/prepared.json')['markets']['US']
    extra=[r for r in yaml.safe_load(Path(late['bridge']).read_text())['sources'] if r['symbol'] not in {e['symbol'] for e in entries}]
    for item in extra:
        f=pd.read_csv(item['path'],index_col=0,parse_dates=True).loc['2022-12-30':'2026-09-30',['open','high','low','close','volume']]
        if f.empty:continue
        path=out/(item['symbol']+'.csv');f.to_csv(path,index_label='date')
        entries.append(dict(symbol=item['symbol'],type='csv',path=str(path),columns={}))
        source_hashes[item['path']]=sha(item['path'])
    for key in ['base_config','bridge']:source_hashes[late[key]]=sha(late[key])
    bridge=out/'bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    save(HERE/'input_manifest.json',dict(original_members=505,publisher_rows=len(raw),quote_sources=review,
        available_quote_frames=len(entries),execution_extra_symbols=[e['symbol'] for e in entries if e['symbol'].removesuffix('.US') not in mapping],
        source_hashes=source_hashes,bridge=str(bridge),bridge_sha256=sha(bridge),reference_path=str(out/'published_total_return_candidates.csv'),
        raw_publisher_subset=str(out/'publisher_subset.parquet'),raw_subset_sha256=sha(out/'publisher_subset.parquet'),
        late_base_config=late['base_config'],network_requests=0,all505_reference_columns_retained=True,production_eligible=False))
    from collections import Counter
    print('EXISTING_INPUTS',len(raw),'publisher rows,',len(entries),'quote frames;source modes',dict(Counter(r['source'] for r in review)),'network0')


if __name__=='__main__':main()
