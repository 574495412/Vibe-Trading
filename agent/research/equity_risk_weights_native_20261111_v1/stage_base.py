"""Reuse byte-identical account inputs and bind the native risk diagnostics."""
from pathlib import Path
import shutil

import pandas as pd
import yaml

from common import HERE, read, save, sha


def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    inputs=protocol['inputs']
    for row in inputs.values():
        assert sha(row['path'])==row['sha256']
    prior=read(inputs['prior_prepared']['path'])
    sealed=read(inputs['prior_completed']['path'])['file_index']
    markets=prior['markets']
    result={}
    deps={row['path']:row['sha256'] for row in inputs.values()}
    deps[str(Path(__file__))]=sha(__file__)
    diag_path=Path(inputs['prior_prepared']['path']).parent/'factor_receipts.json'
    for market,item in markets.items():
        risk=inputs['prior_'+market.lower()+'_total_volatility']
        item['risk_path']=risk['path']
        item['risk_sha256']=risk['sha256']
        risk_data=pd.read_csv(risk['path'],index_col=0)
        dates=item['calendars']['monthly']['decisions']
        assert list(risk_data.index)==dates and risk_data.columns.is_unique
        for field in ('bridge','base_config'):
            path=item[field]
            assert sha(path)==item[field+'_sha256']
            deps[path]=item[field+'_sha256']
        scored=0
        for source in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
            name=source['symbol']
            path=source['path']
            assert sha(path)==item['input_hashes'][path]
            frame=pd.read_csv(path,usecols=['date','score_monthly_baseline'],index_col=0)
            active=frame.score_monthly_baseline.dropna()
            if not len(active):
                continue
            assert name in risk_data and set(active.index)<=set(dates)
            values=risk_data.loc[active.index,name]
            assert values.notna().all() and values.lt(0).all(),(name,values[~values.lt(0)])
            scored+=len(active)
        summary=read(inputs['prior_diagnostics']['path'])['markets'][market]
        assert scored==summary['common_stock_months']
        result[market]=dict(eligible_stock_months=scored,dates=len(dates),same_scoring_and_universe=True,
            risk_factor='core_equity_total_volatility_monthly',
            prior_factor_analysis_calls=summary['native_factor_diagnostics'])
    out=HERE/'runtime/inputs_base'
    out.mkdir(parents=True)
    shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
    shutil.copyfile(diag_path,out/'factor_receipts.json')
    save(out/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),markets=markets,source_and_input_hashes=deps))
    save(HERE/'risk_input_verification.json',result)
    print('PREPARED',result)


if __name__=='__main__':
    main()
