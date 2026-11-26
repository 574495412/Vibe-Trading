"""Use the existing full SPY source rather than a previously cropped input."""
from pathlib import Path
from copy import deepcopy
import numpy as np
import pandas as pd
import yaml
from common import HERE,STUDIES,read,save,freeze,sha


def main():
    original=HERE/'runtime/inputs_account';prep=read(original/'prepared.json')
    source=STUDIES/'factor_etf_combinations_20261105_v1/data.json'
    frame=pd.DataFrame.from_dict(read(source)['prices']['SPY'],orient='index').astype(float)
    frame.index=pd.to_datetime(frame.index);frame=frame.sort_index().loc['2022-12-30':'2026-09-30']
    assert frame.index[0]==pd.Timestamp('2022-12-30') and frame.index[-1]==pd.Timestamp('2026-09-30')
    calendar=prep['markets']['US']['calendars']['monthly']
    assert pd.DatetimeIndex(calendar['decisions']).isin(frame.index).all()
    assert pd.DatetimeIndex(calendar['executions']).isin(frame.index).all()
    for p in ['combined','momentum','acceleration','benchmark']:frame['score_monthly_'+p]=1. if p=='benchmark' else np.nan
    frame['decision_monthly']=frame.index.isin(pd.DatetimeIndex(calendar['decisions'])).astype(int)
    freeze(HERE/'benchmark_completion_plan.json',dict(reason='Existing recent-run SPY input was cropped at2023Mar31; need uniform2023Jan3 start for all8 accounts',
        source=str(source),source_sha256=sha(source),network_requests=0,signals_costs_and_stock_quotes_unchanged=True))
    out=HERE/'runtime/inputs_benchmark_complete';out.mkdir(exist_ok=False)
    path=out/'SPY.US.csv';frame.to_csv(path,index_label='date')
    sources=yaml.safe_load(Path(prep['markets']['US']['bridge']).read_text())['sources']
    entries=[{**r,'path':str(path)} if r['symbol']=='SPY.US' else r for r in sources]
    bridge=out/'bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    updated=deepcopy(prep);item=updated['markets']['US']
    old=next(r for r in sources if r['symbol']=='SPY.US')['path'];item['input_hashes'].pop(old)
    item['input_hashes'][str(path)]=sha(path);item.update(bridge=str(bridge),bridge_sha256=sha(bridge))
    for p in [source,HERE/'benchmark_completion_plan.json']:updated['source_and_input_hashes'][str(p)]=sha(p)
    save(out/'prepared.json',updated);save(out/'protocol.json',read(original/'protocol.json'))
    save(out/'factor_receipts.json',read(original/'factor_receipts.json'))
    print('SPY_COMPLETED from existing source,2022Dec30..2026Sep30;all45 decisions/executions covered;stock inputs unchanged')


if __name__=='__main__':main()
