"""Restore the supported load/evaluation split without changing tradable decisions."""
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from common import HERE,read,save,sha

def main():
    old=HERE/'runtime/inputs_v4';new=HERE/'runtime/inputs_v5';assert not new.exists();meta=read(old/'prepared.json');item=meta['markets']['US'];cfg=read(item['base_config'])
    original=read(HERE.parent/'acceleration_filing_revalidation_20261111_v1/runtime/inputs_v1/prepared.json')['markets']['US'];original_cfg=read(original['base_config']);sources={e['symbol']:e for e in yaml.safe_load(Path(original['bridge']).read_text())['sources']}
    entries=[];prefix_rows={}
    for source in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        current=pd.read_csv(source['path'],index_col=0,parse_dates=True);row=sources[source['symbol']];assert sha(row['path'])==original['input_hashes'][row['path']]
        prefix=pd.read_csv(row['path'],index_col=0,parse_dates=True)[['open','high','low','close','volume']].loc[original_cfg['start_date']:'2023-12-28'].copy()
        for name in source['columns']:prefix[name]=0 if name=='decision_monthly' else np.nan
        extended=pd.concat([prefix.reindex(columns=current.columns),current]);assert extended.index.is_unique and extended.index.is_monotonic_increasing
        if len(current):pd.testing.assert_frame_equal(extended.loc['2023-12-29':],current)
        else:assert extended.loc['2023-12-29':].empty
        path=new/'inputs'/(source['symbol']+'.csv');path.parent.mkdir(parents=True,exist_ok=True);extended.to_csv(path,index_label='date');entries.append({**source,'path':str(path)});prefix_rows[source['symbol']]=len(prefix)
    assert all(prefix_rows[s]>0 for s in ['ATVI.US','DISH.US','PHIN.US'])
    cfg['start_date']=original_cfg['start_date'];assert cfg['evaluation_start_date']=='2024-01-02' and item['calendars']['monthly']['decisions'][0]=='2023-12-29'
    config=new/'base_config.json';save(config,cfg);bridge=new/'data_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries)))
    item.update(base_config=str(config),base_config_sha256=sha(config),bridge=str(bridge),bridge_sha256=sha(bridge),input_hashes={e['path']:sha(e['path']) for e in entries})
    amendment=HERE/'loading_clock_repair.json';save(amendment,dict(reason='Inherited full503 universe includes ATVI/DISH/PHIN with valid historical quotes but no2024 bars. Local loader rejects a wholly empty sliced symbol. Restore original2023-03-31 loading start while evaluation remains2024-01-02 and33 decisions unchanged.',old_prepared_sha256=sha(old/'prepared.json'),prefix_rows=prefix_rows,prior_prefix_scores_all_unknown=True,quote_and_score_values_on_declared_decisions_unchanged=True,no_symbols_removed=True,first_preflight=dict(attempts=5,completed=0,bench_rows=0),source_rows_are_original_frozen_quotes=True))
    for p in [Path(__file__),amendment]:meta['source_and_input_hashes'][str(p)]=sha(p)
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));print('LOADING_CLOCK_RESTORED',cfg['start_date'],'EVALUATION',cfg['evaluation_start_date'],flush=True)

if __name__=='__main__':main()
