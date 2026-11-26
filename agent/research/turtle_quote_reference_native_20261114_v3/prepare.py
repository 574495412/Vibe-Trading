"""Native profile inputs,legacy parity and unchanged quote staging."""
from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,shutil
from copy import deepcopy
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from src.quantlib.turtle_system2 import system2_inputs

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    gate=read(HERE/'preflight_receipt.json');assert gate['status']=='passed'and gate['actual_exit_code']==0 and gate['JUnit_counts']==dict(tests=237,failures=0,errors=0,skipped=0)
    for p,h in gate['source_hashes'].items():assert sha(p)==h,p
    assert shutil.disk_usage(HERE).free>1024**3
    out=HERE/'runtime/inputs';out.mkdir(parents=True,exist_ok=False);protocol=read(HERE/'protocol.json');old=Path(protocol['source_study']);base=Path(protocol['input_owner_study']);original=read(base/'protocol.json');paths={k:ROOT/v for k,v in original['inputs'].items()}
    old_rows=read(old/'runtime/accounts.json');source_run=Path(next(r['run_dir']for r in old_rows if r['key']=='source_standard'))
    bridge_path=source_run/'data_bridge.yaml';bridge=yaml.safe_load(bridge_path.read_text())
    dependencies={str(p):sha(p)for p in paths.values()};dependencies[str(bridge_path)]=sha(bridge_path)
    for p,h in read(old/'evidence_manifest.json')['files'].items():assert sha(p)==h,p;dependencies[p]=h
    for entry in bridge['sources']:dependencies[entry['path']]=sha(entry['path'])
    owners=[ROOT/x for x in ['agent/backtest/loaders/us_quote_reference.py','agent/src/quantlib/turtle_system2.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/cash_unit_orders.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/runner.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','agent/tests/test_us_quote_reference.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','preflight_receipt.json','required_checks.xml','required_checks.log','source_admission.json']]
    for p in owners:
        if p.suffix=='.py'and p.parent==HERE:ast.parse(p.read_text())
    hashes={str(p):sha(p)for p in owners};save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=dependencies,before_new_reference_features_and_accounts=True))
    for p in owners:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    price=panel(paths['price']);blocked=panel(paths['blocked']);fields=['open','high','low','close'];names=['nominal_candidate_'+x for x in fields]
    nominal=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date']+names,filter=ds.field('historical_symbol').isin([s[:-3]for s in price.columns])).to_pandas();nominal['date']=pd.to_datetime(nominal.date)
    ohlc={k:nominal.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=price.columns).rename_axis(columns=None).astype(float)for k in fields}
    print('LEGACY_PARITY_START',price.shape,flush=True)
    legacy=system2_inputs(ohlc,price,blocked);cached=np.load(base/'runtime/inputs/features.npz',allow_pickle=False)
    for k,f in legacy.items():assert np.array_equal(f.to_numpy(),cached[k],equal_nan=True),k
    print('LEGACY_PARITY_COMPLETE',flush=True)
    reference=system2_inputs(ohlc,price,blocked,quote_profile=protocol['source_feature_profile']);print('REFERENCE_FEATURES_COMPLETE',flush=True)
    for k in reference:
        if k not in ('entry','exit'):pd.testing.assert_frame_equal(reference[k],legacy[k],check_exact=True)
    cut=price.index.get_loc('2024-12-31')+1;prefix=system2_inputs({k:f.iloc[:cut]for k,f in ohlc.items()},price.iloc[:cut],blocked.iloc[:cut],quote_profile=protocol['source_feature_profile'])
    for k in reference:pd.testing.assert_frame_equal(reference[k].iloc[:cut],prefix[k],check_exact=True)
    np.savez_compressed(out/'features.npz',dates=price.index.to_numpy(),codes=price.columns.to_numpy(dtype=str),**{k:f.to_numpy()for k,f in reference.items()})
    new_bridge=deepcopy(bridge);hashes_new={}
    for entry in new_bridge['sources']:
        src=panel(entry['path']);symbol=entry['symbol'];dest=out/(symbol+'.csv')
        for k,f in reference.items():src['turtle_'+k]=f[symbol].reindex(src.index).astype(float)if symbol in price else np.nan
        src.to_csv(dest);old_frame=panel(entry['path']);new_frame=panel(dest)
        for key in ['open','high','low','close','volume','turtle_known','turtle_N','turtle_weekly_N','turtle_strength','turtle_scale']:pd.testing.assert_series_equal(old_frame[key],new_frame[key],check_exact=True)
        entry['path']=str(dest);hashes_new[str(dest)]=sha(dest)
    bp=out/'source_bridge.yaml';bp.write_text(yaml.safe_dump(new_bridge,sort_keys=False))
    save(out/'prepared.json',dict(source_bridge=str(bp),source_bridge_sha256=sha(bp),source_input_hashes=hashes_new,source_prior_run=str(source_run)))
    changed={k:int((~np.isclose(reference[k].to_numpy(),legacy[k].to_numpy(),rtol=0,atol=0,equal_nan=True)).sum())for k in ['entry','exit']}
    save(out/'checks.json',dict(shape=list(price.shape),legacy_fields_exact=len(legacy),nonchannel_fields_exact=5,source_OHLCV_and_other_fields_exact=503,reference_changed_cells=changed,prefix_cells_each=len(reference)*cut*price.shape[1],source_scenario_target_eligible=False,source_firstseen_certified=False,new_market_requests=0,new_dividend_action_requests=0))
    for p,h in {**hashes,**dependencies}.items():assert sha(p)==h,p
    print('REFERENCE_PREPARED',json.dumps(read(out/'checks.json')),flush=True)

if __name__=='__main__':main()
