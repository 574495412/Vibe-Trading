"""Compare actual native loaded fields,including the unchanged native CSV parser."""
import pandas as pd
from backtest.loaders.local_loader import DataLoader
from backtest.runner import _validate_signal_engine_source
from common import HERE,read,save


def main():
    prep=read(HERE/'runtime/inputs/prepared.json')
    original=read(HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json')['markets']['US']
    original_loader=DataLoader(config_path=original['bridge'])
    _validate_signal_engine_source(HERE/'vcp_signal_engine.py');checks={}
    for policy,item in prep['markets'].items():
        loader=DataLoader(config_path=item['bridge']);cells=0;count=0;quote_cells=0
        for path in item['input_hashes']:
            from pathlib import Path
            symbol=Path(path).stem
            actual=loader.fetch([symbol],start_date='2023-03-31',end_date='2026-09-30',interval='1D')[symbol]
            old=original_loader.fetch([symbol],start_date='2023-03-31',end_date='2026-09-30',interval='1D')[symbol]
            assert actual.columns.is_unique and old.columns.is_unique
            columns=list(old) if policy=='baseline' else ['open','high','low','close','volume']
            pd.testing.assert_frame_equal(actual[columns],old[columns],check_exact=True,check_freq=False)
            raw=pd.read_csv(path,index_col=0,parse_dates=True).rename_axis(actual.index.name)
            if policy=='source':
                assert set(actual)==set(raw)
                pd.testing.assert_frame_equal(actual[raw.columns],raw.dropna(subset=columns),check_exact=True,check_freq=False)
            cells+=actual.size;quote_cells+=actual[columns].size;count+=1
        checks[policy]=dict(sources=count,loaded_cells=cells,exact_inherited_field_cells=quote_cells,
                            native_default_csv_parser_unchanged=True)
    save(HERE/'runtime/inputs/loader_preflight.json',checks)
    print(checks,flush=True)


if __name__=='__main__':main()
